"""Opt-in Chromium acceptance tests, including REAL Marketplace CORS requests.

Run from the project directory:
    VSIX_BROWSER_TESTS=1 VSIX_LIVE_TESTS=1 python tests/ci_runner.py --pattern test_static_browser.py

The live test needs Internet access and an installed Playwright Chromium. It
downloads a small VSIX into a temporary directory and validates its ZIP contents.
HTTPS_PROXY is honored for browser traffic when configured.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
import zipfile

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
        artifact_dir = os.environ.get("VSIX_ARTIFACT_DIR")
        if artifact_dir:
            context.tracing.start(screenshots=True, snapshots=True, sources=True)
            def save_trace():
                folder = Path(artifact_dir)
                folder.mkdir(parents=True, exist_ok=True)
                context.tracing.stop(path=str(folder / (self._testMethodName + ".zip")))
            self.addCleanup(save_trace)
        return context

    @unittest.skipUnless(os.environ.get("VSIX_LIVE_TESTS") == "1", "Opt-in real Marketplace download")
    def test_pages_subpath_live_search_pagination_details_and_download(self):
        page = self.context().new_page()
        requests, responses, errors = [], [], []
        page.on("request", lambda request: requests.append(request.url))
        page.on("response", lambda response: responses.append(response))
        page.on("pageerror", lambda error: errors.append(str(error)))
        base = os.environ.get("VSIX_SITE_URL") or f"http://127.0.0.1:{self.pages_server.server_port}/vsix_downloader/"
        base = base.rstrip("/") + "/"
        self.ci_stage = "Load website and frontend assets"
        page.goto(base, wait_until="domcontentloaded")
        page.wait_for_function("document.documentElement.dataset.appReady === 'true'")
        self.assertEqual(page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--vsix-style-ready').trim()"), "1")
        self.assertTrue(page.locator('#query').is_visible())
        self.ci_stage = "Search real Marketplace"
        page.locator("#query").fill("python")
        page.locator("#search-form").evaluate("form => form.requestSubmit()")
        page.wait_for_function("document.querySelectorAll('#results > *').length > 0", timeout=90000)
        first_count = page.locator("#results > *").count()
        self.ci_stage = "Load next search results page"
        page.locator("#more").click()
        page.wait_for_function("n => document.querySelectorAll('#results > *').length > n", arg=first_count, timeout=90000)
        self.ci_stage = "Load extension details, versions and README"
        page.evaluate("location.hash = '/extension/esbenp.prettier-vscode'")
        page.wait_for_function("document.querySelector('#version').options.length > 1", timeout=90000)
        page.wait_for_function("document.querySelector('#readme-loading').hidden === true", timeout=90000)
        self.assertIn("Prettier", page.locator("#detail-name").inner_text())
        self.assertGreater(len(page.locator("#readme").inner_text()), 100)
        self.assertFalse(page.locator("#server-options").is_visible())
        self.assertFalse(page.locator("#server-cache").is_visible())
        self.assertFalse(page.locator("#download-mode option[value=server]").count())
        self.assertEqual(page.locator("#platform").input_value(), "linux-x64")
        self.assertFalse(page.locator("#readme script, #readme iframe, #readme [onerror]").count())
        self.ci_stage = "Download real VSIX through the browser"
        with page.expect_download(timeout=90000) as pending:
            page.locator("#download-button").click()
        download = pending.value
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "extension.vsix"
            download.save_as(destination)
            self.assertIsNone(download.failure())
            self.ci_stage = "Validate downloaded ZIP and extension identity"
            self.verify_package(destination, "esbenp", "prettier-vscode")
        download.delete()
        self.ci_stage = "Check browser errors, CORS and asset responses"
        self.assertFalse([url for url in requests if "/api/" in url], "Pages must never call a local API")
        asset_requests = [url for url in requests if url.startswith(base) and any(url.split('?')[0].endswith(ext) for ext in (".js", ".css", ".png"))]
        self.assertGreaterEqual(len(asset_requests), 3)
        self.assertFalse([r.url for r in responses if r.url.startswith(base) and r.status >= 400])
        gallery = [r for r in responses if "extensionquery" in r.url and r.status == 200]
        self.assertTrue(gallery, "Expected a real successful CORS Marketplace query")
        self.assertTrue(any(r.headers.get("access-control-allow-origin") == "*" for r in gallery))
        self.assertEqual(errors, [])

    def verify_package(self, path, publisher, name):
        self.assertGreater(path.stat().st_size, 0)
        with zipfile.ZipFile(path) as archive:
            self.assertIsNone(archive.testzip())
            manifest = json.loads(archive.read("extension/package.json"))
        self.assertEqual((manifest["publisher"], manifest["name"]), (publisher, name))

    def test_static_page_search_details_language_and_download(self):
        """Exercise the Pages frontend without relying on external services."""
        from playwright.sync_api import expect

        context = self.context()
        requests, errors, bad_assets = [], [], []
        version = {"version": "1.0.0", "targetPlatform": "linux-x64", "files": [
            {"assetType": "Microsoft.VisualStudio.Services.Content.Details", "source": "https://fixture.test/readme.md"}]}
        item = {"publisher": {"publisherName": "sample", "displayName": "Sample"},
                "extensionName": "extension", "displayName": "Sample Extension", "versions": [version]}
        def query(route):
            filters = route.request.post_data_json["filters"][0]
            second = filters["pageNumber"] > 1
            entry = {**item, "extensionName": "second", "displayName": "Second Extension"} if second else item
            route.fulfill(json={"results": [{"extensions": [entry], "resultMetadata": [
                {"metadataType": "ResultCount", "metadataItems": [{"name": "TotalCount", "count": 25}]}]}]})
        context.route("**/extensionquery", query)
        context.route("https://fixture.test/readme.md", lambda route: route.fulfill(
            body="# Sample overview\n\nDescription.\n\n## Purpose\n\nUseful tools.", content_type="text/plain"))
        package = io.BytesIO()
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("extension/package.json", json.dumps({"publisher": "sample", "name": "extension"}))
        context.route("**/vspackage*", lambda route: route.fulfill(body=package.getvalue(), headers={
            "Content-Type": "application/vsix", "Content-Disposition": 'attachment; filename="sample.vsix"'}))
        page = context.new_page()
        base = f"http://127.0.0.1:{self.pages_server.server_port}/vsix_downloader/"
        page.on("request", lambda request: requests.append(request.url))
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("response", lambda response: bad_assets.append(response.url) if response.url.startswith(base) and response.status >= 400 else None)
        self.ci_stage = "Load static website, styles and search controls"
        page.goto(base)
        page.wait_for_function("document.documentElement.dataset.appReady === 'true'")
        self.assertEqual(page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--vsix-style-ready').trim()"), "1")
        expect(page.locator('#query'), "The homepage search input must be visible").to_be_visible()
        expect(page.locator('#search-form button'), "The homepage search button must be enabled").to_be_enabled()
        self.ci_stage = "Switch language and retain preference after reload"
        page.locator("#language").click()
        self.assertEqual(page.locator("html").get_attribute("lang"), "zh-CN")
        page.reload()
        self.assertEqual(page.locator("html").get_attribute("lang"), "zh-CN")
        page.locator("#language").click()
        self.assertEqual(page.locator("html").get_attribute("lang"), "en")
        self.ci_stage = "Search extensions and load the next page"
        page.locator("#query").fill("sample")
        page.locator('#search-form button').click()
        page.wait_for_function("document.querySelector('#result-status').textContent.includes('25')")
        page.locator("#more").click()
        page.wait_for_function("document.querySelectorAll('#results > *').length === 2")
        self.ci_stage = "Open extension details and render README"
        page.locator("#results > *").first.click()
        page.wait_for_function("document.querySelector('#readme').textContent.includes('Useful tools')")
        self.assertEqual(page.locator("#detail-name").inner_text(), "Sample Extension")
        self.assertFalse(page.locator("#server-options").is_visible())
        self.assertEqual(page.locator("#platform").input_value(), "linux-x64")
        self.ci_stage = "Download VSIX through the browser"
        with page.expect_download() as pending:
            page.locator("#download-button").click()
        download = pending.value
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.vsix"
            download.save_as(path)
            self.assertIsNone(download.failure())
            self.ci_stage = "Validate downloaded ZIP and extension identity"
            self.verify_package(path, "sample", "extension")
        download.delete()
        self.ci_stage = "Check browser errors and static asset responses"
        self.assertFalse([url for url in requests if "/api/" in url])
        self.assertEqual(bad_assets, [])
        self.assertEqual(errors, [])

    def test_local_mode_retains_server_destination_and_api(self):
        from playwright.sync_api import expect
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
                    expect(page.locator("#shelf-popular > *")).to_have_count(1)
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
        context.grant_permissions(["clipboard-read", "clipboard-write"])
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

        self.ci_stage = "Generate and copy a version-specific Linux download command"
        page.locator('#get-download-command').click()
        page.wait_for_function("document.querySelector('#download-command-message').textContent.includes('copied')")
        command = page.locator('#download-command').input_value()
        self.assertTrue(command.startswith('curl --fail --location --compressed'))
        self.assertIn("'sample.extension-1.10.0-linux-x64.vsix'", command)
        self.assertIn('https://marketplace.visualstudio.com/', command)
        self.assertIn('targetPlatform=linux-x64', command)
        self.assertEqual(page.evaluate('navigator.clipboard.readText()'), command)
        page.locator('#command-tool').select_option('wget')
        page.locator('#copy-download-command').click()
        page.wait_for_function("document.querySelector('#download-command-message').textContent.includes('copied')")
        self.assertTrue(page.locator('#download-command').input_value().startswith('wget --compression=auto'))
        self.assertEqual(page.evaluate('navigator.clipboard.readText()'), page.locator('#download-command').input_value())

        self.ci_stage = "Invalidate stale commands when version or platform changes"
        page.locator('#preview').check()
        self.assertTrue(page.locator('#download-command-panel').is_hidden())
        page.locator('#version').select_option('2.0.0')
        page.locator('#get-download-command').click()
        page.wait_for_function("document.querySelector('#download-command').value.includes('2.0.0')")
        page.locator('#platform').select_option('darwin-arm64')
        self.assertTrue(page.locator('#download-command-panel').is_hidden())
        page.locator('#get-download-command').click()
        page.wait_for_function("document.querySelector('#download-command').value.includes('universal.vsix')")
        self.assertNotIn('targetPlatform=', page.locator('#download-command').input_value())

        self.ci_stage = "Retain a selectable command if clipboard access is denied"
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable:true, value:{writeText:async()=>{throw new Error('Denied')}}})")
        page.locator('#copy-download-command').click()
        page.wait_for_function("document.querySelector('#download-command-message').textContent.includes('Copy failed')")
        self.assertTrue(page.locator('#download-command').input_value())
        page.locator('#language').click()
        self.assertEqual(page.locator('#get-download-command').inner_text(), '获取下载命令')
        self.assertIn('复制失败', page.locator('#download-command-message').inner_text())


    def test_homepage_shelves_cache_prefetch_and_skeletons(self):
        from playwright.sync_api import expect

        def make_entry(prefix, idx, title=None):
            return {
                "publisher": {"publisherName": f"pub-{prefix}", "displayName": f"Pub {prefix}"},
                "extensionName": f"ext-{idx}",
                "displayName": title or f"{prefix} Extension {idx}",
                "shortDescription": f"Description {idx}",
                "statistics": [
                    {"statisticName": "install", "value": 1000 - idx},
                    {"statisticName": "averagerating", "value": 4.5},
                    {"statisticName": "ratingcount", "value": 10},
                ],
                "versions": [{"version": "1.0.0", "targetPlatform": "universal", "files": []}],
            }

        def payload(prefix, size, title_prefix=None):
            return {
                "results": [{
                    "extensions": [
                        make_entry(prefix, i, f"{title_prefix} {i}" if title_prefix else None)
                        for i in range(size)
                    ],
                    "resultMetadata": [
                        {"metadataType": "ResultCount", "metadataItems": [{"name": "TotalCount", "count": 100}]}
                    ],
                }]
            }

        sort_names = {12: "featured", 4: "popular", 10: "recent"}
        requests_seen = []
        pending_recent = []
        reload_phase = None
        pending_reload = []

        def handle_query(route):
            body = json.loads(route.request.post_data or "{}")
            first = (body.get("filters") or [{}])[0]
            sort_by = first.get("sortBy")
            size = int(first.get("pageSize") or 0)
            requests_seen.append((sort_by, size))
            if reload_phase == "hold":
                pending_reload.append((route, sort_by, size))
                return
            if reload_phase == "refresh":
                name = sort_names.get(sort_by, "other")
                route.fulfill(json=payload(name, size, f"Refreshed {name}"))
                return
            if sort_by == 10 and size == 6:
                pending_recent.append(route)
                return
            route.fulfill(json=payload(sort_names.get(sort_by, "other"), size))

        context = self.context()
        context.route("**/extensionquery", handle_query)
        page = context.new_page()
        base = f"http://127.0.0.1:{self.pages_server.server_port}/vsix_downloader/"

        self.ci_stage = "Render fast shelves independently while slow shelf shows skeletons"
        page.goto(base, wait_until="domcontentloaded")
        expect(page.locator("#shelf-popular > .card:not(.card-skeleton)")).to_have_count(24)
        expect(page.locator("#shelf-featured > .card:not(.card-skeleton)")).to_have_count(12)
        expect(page.locator("#shelf-recent > .card-skeleton")).not_to_have_count(0)

        self.ci_stage = "Fulfill slow shelf and verify initial 6-item fetch plus prefetch"
        self.assertTrue(pending_recent)
        for route in pending_recent:
            route.fulfill(json=payload("recent", 6))
        expect(page.locator("#shelf-recent > .card:not(.card-skeleton)")).to_have_count(24)
        for pair in ((4, 6), (4, 24), (12, 6), (12, 12), (10, 6), (10, 24)):
            self.assertIn(pair, requests_seen)

        self.ci_stage = "Serve cached shelves immediately on reload and revalidate in background"
        cached = page.evaluate("JSON.parse(localStorage.getItem('vsix-home-shelves-v1') || 'null')")
        self.assertIsNotNone(cached)
        self.assertEqual(len(cached["shelves"]["popular"]), 24)
        reload_phase = "hold"
        with page.expect_request("**/extensionquery"):
            page.reload(wait_until="domcontentloaded")
        expect(page.locator("#shelf-popular > .card:not(.card-skeleton)")).to_have_count(24)
        expect(page.locator("#shelf-popular .card-skeleton")).to_have_count(0)
        self.assertTrue(pending_reload)
        reload_phase = "refresh"
        for route, sort_by, size in pending_reload:
            name = sort_names.get(sort_by, "other")
            route.fulfill(json=payload(name, size, f"Refreshed {name}"))
        expect(page.locator("#shelf-popular > .card").first).to_contain_text("Refreshed popular 0")


if __name__ == "__main__":
    unittest.main()
