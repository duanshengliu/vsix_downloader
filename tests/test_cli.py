"""Portable command-line contracts; suitable for Linux, macOS and Windows CI."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vsix_downloader import cli


class CliTests(unittest.TestCase):
    def test_default_download_target_is_linux_x64(self):
        with patch.object(cli, "select_version", return_value=("1.2.3", "linux-x64", None)) as select, \
                patch.object(cli, "download", return_value=Path("package.vsix")), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            cli.download_main(["codex"])
        select.assert_called_once_with("openai.chatgpt", None, "linux-x64", False)

    def test_all_platform_options_reach_version_selector(self):
        for target in cli.PLATFORMS:
            with self.subTest(target=target), \
                    patch.object(cli, "select_version", return_value=("1.2.3", target, None)) as select, \
                    patch.object(cli, "download", return_value=Path("package.vsix")), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                cli.download_main(["sample.extension", "--platform", target])
                select.assert_called_once_with("sample.extension", None, target, False)

    def test_conflicting_versions_fail_before_network(self):
        with patch.object(cli, "select_version") as select, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as failure:
                cli.download_main(["codex", "1.2.3", "--version", "1.2.4"])
        self.assertEqual(failure.exception.code, 2)
        select.assert_not_called()


if __name__ == "__main__":
    unittest.main()
