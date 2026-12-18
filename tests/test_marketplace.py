"""Deterministic Marketplace tests; no live service or credentials required."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vsix_downloader import marketplace as subject


def extension():
    return {
        "extensionName": "extension", "displayName": "Sample Extension",
        "publisher": {"publisherName": "sample", "displayName": "Sample Publisher"},
        "shortDescription": "A sample extension",
        "statistics": [{"statisticName": "install", "value": 1234}],
        "versions": [{"version": "1.2.3", "targetPlatform": "linux-x64", "files": []}],
    }


def result(items=None, total=1):
    return {"results": [{"extensions": [extension()] if items is None else items,
                         "resultMetadata": [{"metadataType": "ResultCount", "metadataItems": [
                             {"name": "TotalCount", "count": total}]}]}]}


class MarketplaceTests(unittest.TestCase):
    def test_note_can_be_followed_by_a_list_without_blank_line(self):
        html = subject.render_readme(
            "Note:\n- First item\n- Second item\n\n"
            "~~~text\nNote:\n- Keep code literal\n~~~"
        )
        self.assertIn("<p>Note:</p>", html)
        self.assertIn("<ul>\n<li>First item</li>\n<li>Second item</li>\n</ul>", html)
        self.assertIn("<code>Note:\n- Keep code literal", html)

    def test_alias_and_listing_link_resolve_same_id(self):
        for term in ["codex", "CODEX", "openai.chatgpt", "https://marketplace.visualstudio.com/items?itemName=openai.chatgpt"]:
            with self.subTest(term=term):
                self.assertEqual(subject.resolve_id(term), "openai.chatgpt")

    def test_search_keyword_uses_text_filter(self):
        with patch.object(subject, "query", return_value=result()) as query:
            data = subject.search("Python", page=2, page_size=10)
        filters = query.call_args.args[0]["filters"][0]
        self.assertEqual(filters["pageNumber"], 2)
        self.assertEqual(filters["pageSize"], 10)
        self.assertIn({"filterType": 10, "value": "Python"}, filters["criteria"])
        self.assertEqual(data["items"][0]["id"], "sample.extension")

    def test_cli_alias_remains_full_text_in_web_search(self):
        with patch.object(subject, "query", return_value=result()) as query:
            subject.search("codex")
        criteria = query.call_args.args[0]["filters"][0]["criteria"]
        self.assertIn({"filterType": 10, "value": "codex"}, criteria)

    def test_total_count_drives_pagination(self):
        with patch.object(subject, "query", return_value=result(total=25)):
            first = subject.search("sample", page=1, page_size=24)
            last = subject.search("sample", page=2, page_size=24)
        self.assertEqual(first["total"], 25)
        self.assertTrue(first["hasMore"])
        self.assertFalse(last["hasMore"])

    def test_empty_search_results_are_valid(self):
        with patch.object(subject, "query", return_value=result([], total=0)):
            data = subject.search("unknown")
        self.assertEqual(data["items"], [])
        self.assertFalse(data["hasMore"])

    def test_empty_search_lists_popular_extensions(self):
        with patch.object(subject, "query", return_value=result()) as query:
            subject.search("   ")
        filters = query.call_args.args[0]["filters"][0]
        self.assertEqual(filters["sortBy"], 4)
        self.assertEqual(filters["criteria"], [{"filterType": 8, "value": "Microsoft.VisualStudio.Code"}])

    def test_readme_section_links_stay_local(self):
        html = subject.render_readme("[Go](#get-started) [说明](#说明)\n\n## Get started\n\n### 说明")
        for anchor in ("get-started", "说明"):
            self.assertIn(f'href="#{quote(anchor)}"', html)
            self.assertIn(f'id="{anchor}"', html)

    def test_relative_readme_images_resolve_against_asset_not_loopback(self):
        html = subject.render_readme("![icon](./image.png)", "https://example.test/docs/readme")
        self.assertIn('src="https://example.test/docs/image.png"', html)

    def test_latest_stable_prefers_specific_platform_on_tie(self):
        item = extension()
        item["versions"] = [
            {"version": "1.2.3", "targetPlatform": "universal"},
            {"version": "1.2.3", "targetPlatform": "linux-x64"},
            {"version": "1.2.4", "targetPlatform": "linux-x64", "properties": [
                {"key": "Microsoft.VisualStudio.Code.PreRelease", "value": "true"}]},
            {"version": "99.0.0", "targetPlatform": "win32-x64"},
        ]
        with patch.object(subject, "query", return_value=result([item])):
            stable = subject.select_version("sample.extension", None, "linux-x64", False)
            preview = subject.select_version("sample.extension", None, "linux-x64", True)
        self.assertEqual(stable[:2], ("1.2.3", "linux-x64"))
        self.assertEqual(preview[:2], ("1.2.4", "linux-x64"))

    def test_explicit_version_can_select_preview(self):
        item = extension()
        item["versions"][0]["properties"] = [
            {"key": "Microsoft.VisualStudio.Code.PreRelease", "value": "true"}]
        with patch.object(subject, "query", return_value=result([item])):
            data = subject.select_version("sample.extension", "1.2.3", "linux-x64", False)
        self.assertEqual(data[:2], ("1.2.3", "linux-x64"))

    def test_missing_platform_has_clear_failure(self):
        with patch.object(subject, "query", return_value=result()):
            with self.assertRaises(ValueError):
                subject.select_version("sample.extension", None, "darwin-arm64", False)

    def test_readme_keeps_images_and_blocks_executable_content(self):
        html = subject.render_readme('![Screenshot](https://example.test/image.png)\n\n'
            '[Docs](https://example.test/docs)\n\n'
            '<script>alert(1)</script><img src="x" onerror="alert(2)">\n\n'
            '[Bad](javascript:alert(3))')
        self.assertIn("https://example.test/image.png", html)
        self.assertIn("https://example.test/docs", html)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("onerror=", html.lower())
        self.assertNotIn('href="javascript:', html.lower())


if __name__ == "__main__":
    unittest.main()
