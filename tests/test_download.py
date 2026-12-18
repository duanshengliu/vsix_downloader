"""Offline regressions for resumable and verified package downloads."""
import io
import gzip
from concurrent.futures import CancelledError
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import BadZipFile, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vsix_downloader import download as subject


class Response(io.BytesIO):
    def __init__(self, body, status=200, headers=None, length=None):
        super().__init__(body)
        self.status = status
        self.headers = headers or {}
        self.length = len(body) if length is None else length


def package_bytes(version="1.2.3", target="linux-x64"):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("extension.vsixmanifest", (
            '<PackageManifest xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">'
            f'<Metadata><Identity Publisher="sample" Id="extension" Version="{version}" '
            f'TargetPlatform="{target}"/></Metadata></PackageManifest>'
        ))
        archive.writestr("extension/file.txt", "payload")
    return stream.getvalue()


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.partial = self.path / "package.part"

    def test_range_resume_preserves_existing_bytes(self):
        self.partial.write_bytes(b"abc")
        with patch.object(subject, "urlopen", return_value=Response(b"def", 206, {"Content-Range": "bytes 3-5/6"})) as opener:
            subject.fetch_package("https://example.test/file", self.partial)
        self.assertEqual(self.partial.read_bytes(), b"abcdef")
        self.assertEqual(opener.call_args.args[0].get_header("Range"), "bytes=3-")

    def test_ignored_range_restarts_without_duplicate_bytes(self):
        self.partial.write_bytes(b"abc")
        with patch.object(subject, "urlopen", return_value=Response(b"abcdef")):
            subject.fetch_package("https://example.test/file", self.partial)
        self.assertEqual(self.partial.read_bytes(), b"abcdef")

    def test_wrong_content_range_does_not_append(self):
        self.partial.write_bytes(b"abc")
        with patch.object(subject, "urlopen", return_value=Response(b"def", 206, {"Content-Range": "bytes 0-2/3"})):
            with self.assertRaises(ValueError):
                subject.fetch_package("https://example.test/file", self.partial)
        self.assertEqual(self.partial.read_bytes(), b"abc")

    def test_416_complete_partial_is_kept(self):
        self.partial.write_bytes(b"abc")
        error = HTTPError("https://example.test/file", 416, "range", {"Content-Range": "bytes */3"}, None)
        with patch.object(subject, "urlopen", side_effect=error):
            subject.fetch_package("https://example.test/file", self.partial)
        self.assertEqual(self.partial.read_bytes(), b"abc")

    def test_416_wrong_size_retries_without_range(self):
        self.partial.write_bytes(b"abc")
        error = HTTPError("https://example.test/file", 416, "range", {"Content-Range": "bytes */6"}, None)
        with patch.object(subject, "urlopen", side_effect=[error, Response(b"abcdef")]) as opener:
            subject.fetch_package("https://example.test/file", self.partial)
        self.assertEqual(self.partial.read_bytes(), b"abcdef")
        self.assertIsNone(opener.call_args.args[0].get_header("Range"))

    def test_short_body_keeps_partial_for_retry(self):
        with patch.object(subject, "urlopen", return_value=Response(b"abc", length=6)):
            with self.assertRaises(EOFError):
                subject.fetch_package("https://example.test/file", self.partial)
        self.assertEqual(self.partial.read_bytes(), b"abc")

    def test_verify_identity_rejects_wrong_platform_and_version(self):
        self.partial.write_bytes(package_bytes())
        subject.verify_package(self.partial, ("sample", "extension", "1.2.3", "linux-x64"))
        for expected in [("sample", "extension", "1.2.4", "linux-x64"), ("sample", "extension", "1.2.3", "win32-x64")]:
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                subject.verify_package(self.partial, expected)

    def test_cached_valid_package_needs_no_network(self):
        output = self.path / "sample.extension-1.2.3-linux-x64.vsix"
        output.write_bytes(package_bytes())
        with patch.object(subject, "fetch_package") as fetch:
            actual = subject.download("sample.extension", "1.2.3", "linux-x64", None, self.path)
        self.assertEqual(actual, output)
        fetch.assert_not_called()

    def test_invalid_redownload_preserves_previous_output(self):
        output = self.path / "sample.extension-1.2.3-linux-x64.vsix"
        original = package_bytes()
        output.write_bytes(original)
        def corrupt(_url, partial):
            partial.write_bytes(b"invalid zip")
        with patch.object(subject, "fetch_package", side_effect=corrupt):
            with self.assertRaises(BadZipFile):
                subject.download("sample.extension", "1.2.3", "linux-x64", None, self.path, redownload=True)
        self.assertEqual(output.read_bytes(), original)

    def test_clean_cache_preserves_finished_package_and_unrelated_files(self):
        cache = self.path / ".vsix-cache"
        cache.mkdir()
        partial = cache / "sample.extension-1.2.3-linux-x64.vsix.cdn.part"
        partial.write_bytes(b"partial")
        unrelated = cache / "notes.txt"
        unrelated.write_text("keep")
        finished = self.path / "finished.vsix"
        finished.write_bytes(package_bytes())
        subject.clean_cache(self.path)
        self.assertFalse(partial.exists())
        self.assertTrue(unrelated.exists())
        self.assertTrue(finished.exists())

    def test_clean_cache_skips_active_package(self):
        cache = self.path / ".vsix-cache"
        cache.mkdir()
        filename = "sample.extension-1.2.3-linux-x64.vsix"
        partial = cache / (filename + ".cdn.part")
        partial.write_bytes(b"partial")
        with subject.package_lock(cache, filename):
            result = subject.clean_cache(self.path)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(partial.read_bytes(), b"partial")

    def test_can_cancel_while_waiting_for_package_lock(self):
        cache = self.path / ".vsix-cache"
        cache.mkdir()
        def cancel():
            raise CancelledError()
        with subject.package_lock(cache, "example.vsix"):
            with self.assertRaises(CancelledError):
                with subject.package_lock(cache, "example.vsix", cancel):
                    self.fail("acquired a busy package")
        with subject.package_lock(cache, "example.vsix"):
            pass

    def test_cancel_during_verification_keeps_partial_and_old_output(self):
        filename = "sample.extension-1.2.3-linux-x64.vsix"
        output = self.path / filename
        output.write_bytes(b"old")
        verifying = False
        def on_verify():
            nonlocal verifying
            verifying = True
        def checkpoint():
            if verifying:
                raise CancelledError()
        for wrapped in (False, True):
            with self.subTest(wrapped=wrapped):
                data = package_bytes()
                if wrapped:
                    data = gzip.compress(data)
                with patch.object(subject, "urlopen", return_value=Response(data)):
                    verifying = False
                    with self.assertRaises(CancelledError):
                        subject.download("sample.extension", "1.2.3", "linux-x64", None, self.path,
                                         redownload=True, checkpoint=checkpoint, on_verify=on_verify)
                self.assertEqual(output.read_bytes(), b"old")
                self.assertEqual((self.path / ".vsix-cache" / (filename + ".gallery.part")).read_bytes(), data)
                self.assertEqual(subject.clean_cache(self.path)["removed"], 1)

    def test_gzip_package_download_to_unicode_path(self):
        destination = self.path / "下载 directory" / "custom.vsix"
        original = package_bytes()
        with patch.object(subject, "urlopen", return_value=Response(gzip.compress(original))):
            actual = subject.download("sample.extension", "1.2.3", "linux-x64", None, destination)
        self.assertEqual(actual, destination)
        self.assertEqual(actual.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
