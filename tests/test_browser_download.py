"""Exercise the browser-only relay against a real loopback HTTP origin."""
import gzip
from http.client import HTTPConnection, IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import build_opener, ProxyHandler
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vsix_downloader import web


class Origin(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.encoding = self.headers.get("Accept-Encoding")
        data = self.server.package
        if "gzip" in self.path:
            data = gzip.compress(data)
        if self.path == "/invalid":
            data = b"<html>not a package</html>"
        if self.path == "/offline":
            self.send_error(503)
            return
        self.send_response(200)
        if self.path != "/unknown":
            self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data[:-8] if "short" in self.path else data)

    def log_message(self, *args):
        pass


class BrowserDownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.server = web.Server(("127.0.0.1", 0), cls.folder)
        cls.origin = ThreadingHTTPServer(("127.0.0.1", 0), Origin)
        package = BytesIO()
        with ZipFile(package, "w") as archive:
            archive.writestr("extension/payload", bytes(range(256)) * 4100)
        cls.origin.package = package.getvalue()
        cls.threads = [Thread(target=s.serve_forever, daemon=True) for s in (cls.server, cls.origin)]
        for worker in cls.threads:
            worker.start()

    @classmethod
    def tearDownClass(cls):
        for server, worker in zip((cls.server, cls.origin), cls.threads):
            server.shutdown()
            server.server_close()
            worker.join()
        cls.temp.cleanup()

    def setUp(self):
        opener = patch.object(web, "urlopen", build_opener(ProxyHandler({})).open)
        opener.start()
        self.addCleanup(opener.stop)

    def request(self, path, body=None):
        client = HTTPConnection(*self.server.server_address, timeout=5)
        self.addCleanup(client.close)
        client.request("POST" if body else "GET", path, json.dumps(body) if body else None,
                       {"Content-Type": "application/json"})
        response = client.getresponse()
        self.addCleanup(response.close)
        self.assertTrue(response.getheader("X-Request-ID"))
        return response

    def resolve(self, kind):
        asset = f"http://127.0.0.1:{self.origin.server_port}/{kind}"
        with patch.object(web, "select_version", return_value=("1.2.3", "universal", asset)) as select:
            response = self.request("/api/browser-download", {"id": "sample.extension",
                                    "platform": "linux-x64", "preview": True, "version": "1.2.3"})
            self.assertEqual(response.status, 200)
            select.assert_called_once_with("sample.extension", "1.2.3", "linux-x64", True)
            data = json.load(response)
        self.assertEqual(data["requestedPlatform"], "linux-x64")
        self.assertEqual(data["platform"], "universal")
        self.assertEqual(data["version"], "1.2.3")
        self.assertEqual(data["filename"], "sample.extension-1.2.3-universal.vsix")
        self.assertRegex(data["url"], r"^/api/browser-files/[a-f0-9]{32}$")
        return data["url"]

    def test_plain_and_wrapped_packages_pass_through_without_disk(self):
        for kind in ("plain", "gzip", "unknown"):
            with self.subTest(kind=kind), patch.object(web, "download") as save, patch.object(Path, "open", side_effect=AssertionError("disk write")):
                response = self.request(self.resolve(kind))
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), self.origin.package)
                self.assertEqual(self.origin.encoding, "identity")
                self.assertIn('filename="sample.extension-1.2.3-universal.vsix"', response.getheader("Content-Disposition"))
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                length = str(len(self.origin.package)) if kind == "plain" else None
                self.assertEqual(response.getheader("Content-Length"), length)
                save.assert_not_called()
        self.assertFalse(self.server.jobs)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_upstream_errors_before_headers_are_json(self):
        for kind in ("invalid", "offline"):
            with self.subTest(kind=kind), self.assertLogs(web.logger, "ERROR"):
                response = self.request(self.resolve(kind))
                self.assertEqual(response.status, 502)
                self.assertEqual(json.load(response)["code"], "upstream_error")

    def test_short_upstream_is_not_successful_eof(self):
        for kind in ("short", "gzip-short"):
            with self.subTest(kind=kind), self.assertLogs(web.logger, "ERROR") as logs:
                response = self.request(self.resolve(kind))
                self.assertEqual(response.status, 200)
                with self.assertRaises(IncompleteRead):
                    response.read()
                self.assertIn("response interrupted", str(logs.output))

    def test_expired_ticket_is_rejected_before_fetch(self):
        url = self.resolve("plain")
        token = url.rsplit("/", 1)[-1]
        self.server.browser_files[token] = (0, "unused", "unused")
        with patch.object(web, "urlopen") as fetch, self.assertLogs(web.logger, "ERROR"):
            response = self.request(url)
            self.assertEqual(response.status, 404)
            self.assertNotIn(token, json.load(response)["path"])
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
