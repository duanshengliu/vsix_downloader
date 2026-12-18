"""Opt-in Chromium acceptance tests, including REAL Marketplace CORS requests.

Run from the project directory:
    VSIX_BROWSER_TESTS=1 python -m unittest discover -s tests -p test_static_browser.py -v

The live test needs Internet access and an installed Playwright Chromium. It does
not download a VSIX: the final navigation is intercepted after resolving its URL.
HTTPS_PROXY is honored for browser traffic when configured.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vsix_downloader import web

STATIC = Path(__file__).resolve().parents[1] / "static"


class PagesHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if not path.startswith("/vsix_downloader/"):
            return str(STATIC / "does-not-exist")
        return super().translate_path(path.removeprefix("/vsix_downloader"))

    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get("VSIX_BROWSER_TESTS") == "1", "Opt-in live Chromium acceptance test")
class BrowserAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.playwright = sync_playwright().start()
        options = {"headless": True}
        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
        if proxy:
            options["proxy"] = {"server": proxy, "bypass": "localhost,127.0.0.1"}
        cls.browser = cls.playwright.chromium.launch(**options)
        cls.pages_server = ThreadingHTTPServer(("127.0.0.1", 0), partial(PagesHandler, directory=str(STATIC)))
        cls.worker = Thread(target=cls.pages_server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.pages_server.shutdown()
        cls.pages_server.server_close()
        cls.worker.join()
        cls.browser.close()
        cls.playwright.stop()

    def context(self):
        context = self.browser.new_context(ignore_https_errors=True, locale="en-US")
        self.addCleanup(context.close)
        return context

    def test_pages_subpath_live_search_pagination_details_and_download(self):
        page = self.context().new_page()
        requests, responses, errors = [], [], []
        page.on("request", lambda request: requests.append(request.url))
        page.on("response", lambda response: responses.append(response))
        page.on("pageerror", lambda error: errors.append(str(error)))
        base = f"http://127.0.0.1:{self.pages_server.server_port}/vsix_downloader/"
        page.goto(base, wait_until="domcontentloaded")
        page.wait_for_function("document.documentElement.dataset.appReady === 'true'")
        page.locator("#query").fill("python")
        page.locator("#search-form").evaluate("form => form.requestSubmit()")
        page.wait_for_function("document.querySelectorAll('#results > *').length > 0", timeout=90000)
        first_count = page.locator("#results > *").count()
        page.locator("#more").click()
        page.wait_for_function("n => document.querySelectorAll('#results > *').length > n", arg=first_count, timeout=90000)
        page.evaluate("location.hash = '/extension/ms-python.python'")
        page.wait_for_function("document.querySelector('#version').options.length > 1", timeout=90000)
        page.wait_for_function("document.querySelector('#readme-loading').hidden === true", timeout=90000)
        self.assertIn("Python", page.locator("#detail-name").inner_text())
        self.assertGreater(len(page.locator("#readme").inner_text()), 100)
        self.assertFalse(page.locator("#server-options").is_visible())
        self.assertFalse(page.locator("#server-cache").is_visible())
        self.assertFalse(page.locator("#download-mode option[value=server]").count())
        self.assertEqual(page.locator("#platform").input_value(), "linux-x64")
        self.assertFalse(page.locator("#readme script, #readme iframe, #readme [onerror]").count())
        page.evaluate("""document.addEventListener('click', event => {
          const link = event.target.closest('a');
          if (link && /(?:vspackage|vsix|VSIXPackage)/i.test(link.href) && !link.href.includes('items?')) {
            window.__resolvedDownload = {url:link.href, filename:link.download};
            event.preventDefault();
          }
        }, true)""")
        page.locator("#download-button").click()
        page.wait_for_function("Boolean(window.__resolvedDownload)", timeout=90000)
        resolved = page.evaluate("window.__resolvedDownload")
        self.assertTrue(resolved["url"].startswith("https://"))
        self.assertTrue(resolved["filename"].endswith(".vsix"))
        self.assertFalse([url for url in requests if "/api/" in url], "Pages must never call a local API")
        asset_requests = [url for url in requests if url.startswith(base) and any(url.split('?')[0].endswith(ext) for ext in (".js", ".css", ".png"))]
        self.assertGreaterEqual(len(asset_requests), 3)
        self.assertFalse([r.url for r in responses if r.url.startswith(base) and r.status >= 400])
        gallery = [r for r in responses if "extensionquery" in r.url and r.status == 200]
        self.assertTrue(gallery, "Expected a real successful CORS Marketplace query")
        self.assertTrue(any(r.headers.get("access-control-allow-origin") == "*" for r in gallery))
        self.assertEqual(errors, [])

    def test_local_mode_retains_server_destination_and_api(self):
        with tempfile.TemporaryDirectory() as folder:
            server = web.Server(("127.0.0.1", 0), Path(folder))
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                item = {"id": "sample.extension", "name": "Local Extension", "publisher": "Sample", "description": "Local", "versions": []}
                with patch.object(web, "search", return_value={"items": [item], "total": 1, "page": 1, "pageSize": 24, "hasMore": False}):
                    page = self.context().new_page()
                    requests = []
                    page.on("request", lambda request: requests.append(request.url))
                    page.goto(f"http://127.0.0.1:{server.server_port}/", wait_until="domcontentloaded")
                    page.wait_for_function("document.querySelectorAll('#results > *').length === 1")
                    self.assertEqual(page.locator("#download-mode option[value=server]").count(), 1)
                    self.assertTrue(any("/api/search" in url for url in requests))
                    self.assertEqual(page.locator("#platform").input_value(), "linux-x64")
            finally:
                server.shutdown()
                server.server_close()
                worker.join()

    def test_adapter_version_resolution_and_untrusted_readme(self):
        """Deterministic edge cases supplement the separate REAL CORS test."""
        context = self.context()
        versions = [
            {"version": "2.0.0", "targetPlatform": "linux-x64", "properties": [
                {"key": "Microsoft.VisualStudio.Code.PreRelease", "value": "true"}]},
            {"version": "1.10.0", "targetPlatform": "universal"},
            {"version": "1.10.0", "targetPlatform": "linux-x64"},
            {"version": "1.9.0", "targetPlatform": "win32-x64"},
        ]
        for version in versions:
            version["files"] = [{"assetType": "Microsoft.VisualStudio.Services.Content.Details", "source": "https://fixture.test/readme.md"}]
        fixture = {"publisher": {"publisherName": "sample", "displayName": "Sample"},
                   "extensionName": "extension", "displayName": "Fixture", "versions": versions}
        response = {"results": [{"extensions": [fixture], "resultMetadata": [
            {"metadataType": "ResultCount", "metadataItems": [{"name": "TotalCount", "count": 1}]}]}]}
        context.route("**/extensionquery", lambda route: route.fulfill(json=response))
        malicious = ('# Safe heading\n\n![Screen](https://fixture.test/screen.png)\n\n'
                     '<script>window.__xss=true</script><img src="x" onerror="window.__xss=true">'
                     '<iframe src="https://attacker.test"></iframe>'
                     '<a href="javascript:window.__xss=true">Danger</a>\n\n'
                     '[Documentation](https://fixture.test/docs)')
        context.route("https://fixture.test/readme.md", lambda route: route.fulfill(body=malicious, content_type="text/plain"))
        context.route("https://fixture.test/screen.png", lambda route: route.fulfill(status=404))
        page = context.new_page()
        page.goto(f"http://127.0.0.1:{self.pages_server.server_port}/vsix_downloader/", wait_until="domcontentloaded")
        page.wait_for_function("Boolean(window.VsixMarketplace)")
        choices = page.evaluate("""async () => {
          const api = window.VsixMarketplace;
          const options = {id:'sample.extension', platform:'linux-x64'};
          const stable = await api.resolveDownload(options);
          const preview = await api.resolveDownload({...options, preview:true});
          const explicit = await api.resolveDownload({...options, version:'2.0.0'});
          const universal = await api.resolveDownload({...options, platform:'darwin-arm64'});
          let missing;
          try { await api.resolveDownload({...options, version:'9.9.9'}); } catch(error) { missing = error.code; }
          return {stable, preview, explicit, universal, missing};
        }""")
        self.assertEqual((choices["stable"]["version"], choices["stable"]["platform"]), ("1.10.0", "linux-x64"))
        self.assertEqual(choices["preview"]["version"], "2.0.0")
        self.assertEqual(choices["explicit"]["version"], "2.0.0")
        self.assertEqual(choices["universal"]["platform"], "universal")
        self.assertEqual(choices["missing"], "no_package")
        self.assertIn("targetPlatform=linux-x64", choices["stable"]["url"])
        self.assertNotIn("targetPlatform=", choices["universal"]["url"])
        page.evaluate("location.hash='/extension/sample.extension'")
        page.wait_for_function("document.querySelector('#readme').textContent.includes('Safe heading')")
        self.assertFalse(page.locator("#readme script, #readme iframe, #readme [onerror], #readme a[href^='javascript:']").count())
        self.assertIsNone(page.evaluate("window.__xss"))
        self.assertEqual(page.locator('#readme img[src="https://fixture.test/screen.png"]').count(), 1)
        self.assertEqual(page.locator('#readme a[href="https://fixture.test/docs"]').count(), 1)


if __name__ == "__main__":
    unittest.main()
