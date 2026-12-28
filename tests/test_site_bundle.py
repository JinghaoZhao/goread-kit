import json
from pathlib import Path
import re
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = REPO_ROOT / "site"


class TestSiteBundle(unittest.TestCase):
    def test_index_html_json_ld_and_honest_boundaries(self) -> None:
        index_path = SITE_DIR / "index.html"
        self.assertTrue(index_path.is_file())
        html = index_path.read_text(encoding="utf-8")

        # Zero em-dashes or spaced en-dashes and zero transition: all
        self.assertNotIn("\u2014", html)
        self.assertNotIn(" \u2013 ", html)
        self.assertNotRegex(html, r"transition\s*:\s*all")

        # Valid embedded JSON-LD graph
        m = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            html,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m)
        payload = json.loads(m.group(1))
        types = {node.get("@type") for node in payload.get("@graph", [])}
        self.assertEqual(types, {"SoftwareApplication", "SoftwareSourceCode", "FAQPage"})

        # Strict storefront and undeployed subpath boundaries
        self.assertNotIn("goread.madvincent.app/android", html)
        self.assertNotIn("goread.madvincent.app/pocket-alternative", html)
        self.assertIn("Google Play", html)
        self.assertTrue("not yet live" in html or "pending" in html)
        self.assertIn("Mainland China", html)
        self.assertIn("https://goread.madvincent.app/#preview", html)
        self.assertIn("https://apps.apple.com/app/id6845899205", html)
        self.assertIn("https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1", html)

    def test_llms_txt_sitemap_and_robots_exist_with_honest_claims(self) -> None:
        llms = (SITE_DIR / "llms.txt").read_text(encoding="utf-8")
        sitemap = (SITE_DIR / "sitemap.xml").read_text(encoding="utf-8")
        robots = (SITE_DIR / "robots.txt").read_text(encoding="utf-8")

        self.assertIn("# GoRead & goread-kit", llms)
        self.assertIn("Not available on the Mainland China (`cn`) App Store", llms)
        self.assertIn("Google Play Store listing is not yet live", llms)
        self.assertNotIn("goread.madvincent.app/android", llms)
        self.assertNotIn("goread.madvincent.app/pocket-alternative", llms)
        self.assertIn("https://jinghaozhao.github.io/goread-kit/llms.txt", sitemap)
        self.assertIn("Sitemap: https://jinghaozhao.github.io/goread-kit/sitemap.xml", robots)


if __name__ == "__main__":
    unittest.main()
