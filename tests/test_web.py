"""Loopback HTTP boundary tests with all Marketplace traffic mocked."""
from http.client import HTTPConnection
import json
import socket
from pathlib import Path
import sys
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vsix_downloader import web


class WebTests(unittest.TestCase):
    def test_download_link_uses_public_url_without_creating_relay_or_job(self):
        for actual in ("linux-x64", "universal"):
            with self.subTest(platform=actual), patch.object(web, "select_version", return_value=(
                "1.2.3", actual, "https://cdn.example.test/package"
            )) as select, patch.object(self.server, "add_browser_file") as relay:
                status, data = self.request("/api/download-link", "POST", {
                    "id": "sample.extension", "platform": "linux-x64", "version": "1.2.3", "preview": True
                })
                self.assertEqual(status, 200)
                self.assertEqual(data["filename"], f"sample.extension-1.2.3-{actual}.vsix")
                self.assertEqual(data["platform"], actual)
                self.assertEqual(data["requestedPlatform"], "linux-x64")
                self.assertTrue(data["url"].startswith("https://marketplace.visualstudio.com/"))
                self.assertNotIn("cdn.example", data["url"])
                self.assertNotIn("127.0.0.1", data["url"])
                self.assertEqual("targetPlatform=" in data["url"], actual != "universal")
                select.assert_called_once_with("sample.extension", "1.2.3", "linux-x64", True)
                relay.assert_not_called()

    def test_download_link_reports_missing_package(self):
        with patch.object(web, "select_version", side_effect=web.NoPackage("No matching package")):
            status, data = self.request("/api/download-link", "POST", {"id": "sample.extension"})
        self.assertEqual(status, 404)
        self.assertEqual(data["code"], "no_package")

    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.server = web.Server(("127.0.0.1", 0), output=Path(cls.directory.name))
        cls.worker = Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()
        cls.directory.cleanup()

    def request(self, path, method="GET", body=None, headers=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            values = {"Content-Type": "application/json"}
            values.update(headers or {})
            connection.request(method, path, None if body is None else json.dumps(body), values)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_static_assets_have_expected_types_markers_and_distinct_ids(self):
        seen = set()
        for asset, mime, marker in [
            ("app.css", "text/css", b"--vsix-style-ready"),
            ("health.js", "text/javascript", b"/api/client-error"),
            ("app.js", "text/javascript", b"/api/search"),
        ]:
            with self.subTest(asset=asset):
                client = HTTPConnection(*self.server.server_address, timeout=3)
                try:
                    client.request("GET", "/static/" + asset)
                    response = client.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers.get_content_type(), mime)
                    self.assertIn(marker, response.read())
                    self.assertEqual(len(response.getheader("X-Request-ID") or ""), 12)
                    seen.add(response.getheader("X-Request-ID"))
                finally:
                    client.close()
        self.assertEqual(len(seen), 3)

    def test_internal_error_correlates_header_body_and_trace_without_query(self):
        client = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            with patch.object(web, "search", side_effect=RuntimeError("lookup failed")), self.assertLogs(web.logger, "ERROR") as logs:
                client.request("GET", "/api/search?q=private-keyword")
                response = client.getresponse()
                data = json.load(response)
            self.assertEqual(response.status, 500)
            self.assertEqual(response.getheader("X-Request-ID"), data["requestId"])
            self.assertEqual((data["method"], data["path"], data["status"]), ("GET", "/api/search", 500))
            self.assertEqual(data["message"], data["error"])
            self.assertEqual(data["code"], "internal_error")
            self.assertIn(data["requestId"], logs.output[0])
            self.assertIn("Traceback", logs.output[0])
            self.assertNotIn("private-keyword", str(logs.output))
        finally:
            client.close()

    def test_browser_reports_are_bounded_and_redact_urls(self):
        payload = dict(kind="rejection", path="/detail?token=private", message="m" * 3000,
                       stack="https://example.test/script?key=secret\n" + "s" * 9000)
        with self.assertLogs(web.logger, "ERROR") as logs:
            status, result = self.request("/api/client-error", "POST", payload)
        self.assertEqual(status, 200)
        self.assertIn(result["requestId"], logs.output[0])
        report = json.loads(logs.output[0].split("Browser ", 1)[1])
        self.assertEqual(report["path"], "/detail")
        self.assertNotIn("secret", report["stack"])
        self.assertEqual((len(report["message"]), len(report["stack"])), (2048, 8192))
        self.assertEqual(self.request("/api/client-error", "POST", payload, {"Origin": "https://foreign.test"})[0], 403)
        self.assertEqual(self.request("/api/client-error", "POST", {"message": 5})[0], 400)

    def test_failed_job_logs_matching_error_id(self):
        job = web.Job()
        with patch.object(web, "select_version", side_effect=RuntimeError("query")), self.assertLogs(web.logger, "ERROR") as logs:
            job.run("sample.extension", "", "linux-x64", False, self.server.output, False)
        self.assertEqual(job.snapshot()["status"], "error")
        for field in [job.job, job.snapshot()["errorId"], "sample.extension", "Traceback"]:
            self.assertIn(field, logs.output[0])

    def test_unexpected_failure_after_headers_does_not_append_an_error_response(self):
        def interrupted(handler):
            handler.headers_for(200, "application/octet-stream", 20)
            handler.end_headers()
            handler.wfile.write(b"partial")
            raise RuntimeError("interrupted")
        host, port = self.server.server_address
        with patch.object(web.Handler, "dispatch", interrupted), self.assertLogs(web.logger, "ERROR"):
            with socket.create_connection((host, port), timeout=5) as client:
                client.sendall(f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())
                with client.makefile("rb") as response:
                    headers, body = response.read().split(b"\r\n\r\n", 1)
                self.assertIn(b"X-Request-ID:", headers)
                self.assertEqual(body, b"partial")

    def test_static_stylesheet_contains_css_instead_of_javascript(self):
        client = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            client.request("GET", "/static/app.css")
            response = client.getresponse()
            css = response.read().decode()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "text/css")
            self.assertTrue(css.lstrip().startswith(":root"))
            self.assertIn("--vsix-style-ready: 1", css)
            self.assertIn(".cards { display: grid", css)
            self.assertNotIn("const $ =", css)
        finally:
            client.close()

    def test_facts_stream_delivers_groups_without_waiting_for_project(self):
        release = Event()

        def groups(extension):
            yield "categories", ["Debuggers"]
            yield "moreInfo", {"id": extension, "version": "1.0.0"}
            if not release.wait(5):
                raise TimeoutError("client did not receive initial groups")
            yield "project", {"repository": "https://github.com/example/project", "issues": 3}

        client = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            with patch.object(self.server, "extension_facts", side_effect=groups), \
                    patch.object(self.server, "extension_readme") as readme:
                client.request("GET", "/api/facts?id=sample.extension&stream=1")
                response = client.getresponse()
                self.assertEqual(json.loads(response.readline()), {"status": "loading"})
                self.assertEqual(json.loads(response.readline()),
                                 {"section": "categories", "data": ["Debuggers"]})
                self.assertEqual(json.loads(response.readline())["section"], "moreInfo")
                release.set()
                remaining = [json.loads(line) for line in response]
                self.assertEqual(remaining[0]["data"]["issues"], 3)
                self.assertEqual(remaining[-1], {"done": True})
                readme.assert_not_called()
        finally:
            release.set()
            client.close()

    def test_readme_stream_starts_before_upstream_and_preserves_whole_blocks(self):
        release = Event()
        blocks = ['<h2 id="说明">说明</h2>', '<pre><code>&lt;tag&gt;\n&amp;</code></pre>',
                  '<ul><li>A<br>B<ul><li>C</li></ul></li></ul>', '<img src="https://example.test/i">']

        def slow_readme(extension):
            if not release.wait(5):
                raise TimeoutError("client did not receive loading event")
            return "\n".join(blocks)

        client = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            with patch.object(self.server, "extension_readme", side_effect=slow_readme):
                client.request("GET", "/api/readme?id=sample.extension&stream=1")
                response = client.getresponse()
                self.assertEqual(response.headers.get_content_type(), "application/x-ndjson")
                self.assertEqual(json.loads(response.readline()), {"status": "loading"})
                release.set()
                self.assertEqual([json.loads(line) for line in response],
                                 [{"html": "".join(blocks)}, {"done": True}])
        finally:
            release.set()
            client.close()

    def test_readme_stream_error_terminates_with_code(self):
        client = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            with patch.object(self.server, "extension_readme", side_effect=URLError("offline")):
                client.request("GET", "/api/readme?id=sample.extension&stream=1")
                response = client.getresponse()
                loading, error = [json.loads(line) for line in response]
                self.assertEqual(response.getheader("X-Request-ID"), error["requestId"])
                self.assertEqual(loading, {"status": "loading"})
                self.assertEqual(error["code"], "upstream_error")
                self.assertIn("error", error)
        finally:
            client.close()

    def test_readme_default_keeps_json_contract(self):
        with patch.object(self.server, "extension_readme", return_value="<p>ok</p>"):
            self.assertEqual(self.request("/api/readme?id=sample.extension"), (200, {"readme": "<p>ok</p>"}))

    def test_file_response_ends_after_exact_content_length(self):
        path = Path(self.directory.name) / "sample.vsix"
        payload = b"x" * (1024 * 1024) + b"tail"
        path.write_bytes(payload)
        job = web.Job()
        job.update(status="done", output=str(path), filename=path.name)
        self.server.jobs[job.job] = job
        host, port = self.server.server_address
        with socket.create_connection((host, port), timeout=5) as client:
            client.sendall((f"GET /api/jobs/{job.job}/file HTTP/1.1\r\nHost: {host}:{port}\r\n"
                            "Connection: keep-alive\r\n\r\n").encode())
            with client.makefile("rb") as response:
                headers = []
                while line := response.readline().strip():
                    headers.append(line)
                self.assertIn(b"Connection: close", headers)
                self.assertIn(f"Content-Length: {len(payload)}".encode(), headers)
                self.assertEqual(response.read(len(payload)), payload)
                self.assertEqual(response.read(1), b"")

    def test_search_preserves_page_parameters(self):
        with patch.object(web, "search", return_value={"items": []}) as search:
            status, body = self.request("/api/search?q=Python&page=2&pageSize=10")
        self.assertEqual(status, 200)
        search.assert_called_once_with("Python", 2, 10)

    def test_marketplace_network_failure_returns_json_502(self):
        with patch.object(web, "search", side_effect=URLError("offline")):
            status, body = self.request("/api/search?q=Python")
        self.assertEqual(status, 502)
        self.assertIn("error", body)

    def test_invalid_pagination_returns_json_400(self):
        status, body = self.request("/api/search?q=Python&page=invalid")
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_untrusted_host_is_rejected_before_search(self):
        with patch.object(web, "search") as search:
            status, _ = self.request("/api/search?q=Python", headers={"Host": "attacker.test"})
        self.assertEqual(status, 403)
        search.assert_not_called()

    def test_foreign_origin_cannot_create_download(self):
        status, _ = self.request("/api/download", "POST", {"id": "sample.extension"},
                                 {"Origin": "https://attacker.test"})
        self.assertEqual(status, 403)

    def test_invalid_platform_is_rejected_before_job_submission(self):
        with patch.object(self.server.pool, "submit") as submit:
            status, _ = self.request("/api/download", "POST", {"id": "sample.extension", "platform": "invalid"})
        self.assertEqual(status, 400)
        submit.assert_not_called()

    def test_missing_job_is_json_404(self):
        status, body = self.request("/api/jobs/" + "0" * 32)
        self.assertEqual(status, 404)
        self.assertIn("error", body)

    def test_non_object_json_is_rejected(self):
        status, _ = self.request("/api/download", "POST", ["sample.extension"])
        self.assertEqual(status, 400)

    def test_diagnostic_formatter_colors_levels_without_mutating_record(self):
        import logging

        colored = web.DiagnosticFormatter("%(asctime)s %(levelname)7s %(message)s", use_color=True)
        plain = web.DiagnosticFormatter("%(asctime)s %(levelname)7s %(message)s", use_color=False)
        for level, name, code in [
            (logging.INFO, "INFO", "32"),
            (logging.WARNING, "WARNING", "33"),
            (logging.ERROR, "ERROR", "31"),
            (logging.CRITICAL, "CRITICAL", "31"),
        ]:
            with self.subTest(level=name):
                record = logging.LogRecord("test", level, __file__, 1, "hello", (), None)
                plain_line = plain.format(record)
                prefix = f"{record.asctime} {name:>7}"
                self.assertEqual(colored.format(record), f"\033[{code}m{prefix}\033[0m hello")
                self.assertEqual(record.levelname, name)
                self.assertEqual(plain_line, f"{prefix} hello")

    def test_supports_color_respects_tty_and_no_color(self):
        import os

        class FakeStream:
            def __init__(self, tty):
                self._tty = tty
            def isatty(self):
                return self._tty

        self.assertFalse(web._supports_color(FakeStream(False)))
        with patch.dict(os.environ, {}, clear=True), patch.object(web.sys, "platform", "linux"):
            self.assertTrue(web._supports_color(FakeStream(True)))
        with patch.dict(os.environ, {"NO_COLOR": "1"}, clear=True), patch.object(web.sys, "platform", "linux"):
            self.assertFalse(web._supports_color(FakeStream(True)))
        with patch.dict(os.environ, {}, clear=True), patch.object(web.sys, "platform", "win32"),                 patch.object(web, "_enable_windows_ansi", return_value=True) as enable:
            self.assertTrue(web._supports_color(FakeStream(True)))
            enable.assert_called_once()


    def test_homepage_shelf_search_is_cached_with_ttl(self):
        payload = {"items": [{"id": "sample.ext", "name": "Sample"}], "total": 1, "page": 1, "pageSize": 6, "hasMore": False}
        self.server.shelf_cache.clear()
        with patch.object(web, "search", return_value=payload) as mocked:
            first_status, first_body = self.request("/api/search?q=&page=1&pageSize=6&sort=popular")
            second_status, second_body = self.request("/api/search?q=&page=1&pageSize=6&sort=popular")
            self.assertEqual((first_status, second_status), (200, 200))
            self.assertEqual(first_body, payload)
            self.assertEqual(second_body, payload)
            self.assertEqual(mocked.call_count, 1)
            # Non-empty search queries must not be served from shelf cache.
            self.request("/api/search?q=python&page=1&pageSize=24")
            self.assertEqual(mocked.call_count, 2)


if __name__ == "__main__":
    unittest.main()
