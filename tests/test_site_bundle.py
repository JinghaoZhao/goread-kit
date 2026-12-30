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
        self.assertIn('id="tab-vault"', html)
        self.assertIn('id="tab-backup"', html)
        self.assertIn("goread-anki-cards.tsv", html)
        self.assertIn("unpacked-library.md", html)
        self.assertIn("GoReadLibrary", html)
        self.assertIn("https://goread.madvincent.app/#preview", html)
        self.assertIn("https://apps.apple.com/app/id6845899205", html)
        self.assertIn("https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1", html)
        self.assertIn("goodlinks_json", html)
        self.assertIn("safari_plist", html)
        self.assertIn("com.apple.ReadingList", html)
        self.assertIn("GoRead-MOC.md", html)

    def test_buyer_guide_page_json_ld_and_honest_boundaries(self) -> None:
        guide_path = SITE_DIR / "ios-bilingual-read-later-obsidian.html"
        self.assertTrue(guide_path.is_file())
        guide = guide_path.read_text(encoding="utf-8")
        self.assertNotIn("\u2014", guide)
        self.assertNotIn(" \u2013 ", guide)
        self.assertNotRegex(guide, r"transition\s*:\s*all")
        self.assertNotIn("goread.madvincent.app/android", guide)
        self.assertNotIn("goread.madvincent.app/pocket-alternative", guide)
        self.assertIn("Mainland China cn", guide)
        self.assertIn("Google Play not yet live", guide)
        self.assertIn("Duoreader", guide)
        self.assertIn("Bilingual Reader Pro", guide)
        self.assertIn("Librai", guide)
        self.assertIn("Bookmarks.plist", guide)
        m = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            guide,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m)
        payload = json.loads(m.group(1))
        types = {node.get("@type") for node in payload.get("@graph", [])}
        self.assertEqual(types, {"TechArticle", "FAQPage"})

        zh_path = SITE_DIR / "zh-ios-bilingual-read-later-obsidian.html"
        self.assertTrue(zh_path.is_file())
        zh_html = zh_path.read_text(encoding="utf-8")
        self.assertNotIn("\u2014", zh_html)
        self.assertNotIn(" \u2013 ", zh_html)
        self.assertNotRegex(zh_html, r"transition\s*:\s*all")
        self.assertNotIn("goread.madvincent.app/android", zh_html)
        self.assertNotIn("goread.madvincent.app/pocket-alternative", zh_html)
        self.assertIn("cn", zh_html)
        self.assertIn("Google Play 尚未上架", zh_html)
        self.assertIn('hreflang="en"', zh_html)
        m_zh = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            zh_html,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m_zh)
        zh_payload = json.loads(m_zh.group(1))
        zh_types = {node.get("@type") for node in zh_payload.get("@graph", [])}
        self.assertEqual(zh_types, {"TechArticle", "FAQPage"})

        audio_path = SITE_DIR / "bilingual-article-audio-commute-ios.html"
        self.assertTrue(audio_path.is_file())
        audio_html = audio_path.read_text(encoding="utf-8")
        self.assertNotIn("\u2014", audio_html)
        self.assertNotIn(" \u2013 ", audio_html)
        self.assertNotRegex(audio_html, r"transition\s*:\s*all")
        self.assertNotIn("goread.madvincent.app/android", audio_html)
        self.assertNotIn("goread.madvincent.app/pocket-alternative", audio_html)
        self.assertNotIn("pending", audio_html.lower())
        self.assertIn("Mainland China cn", audio_html)
        self.assertIn("Google Play not yet live", audio_html)
        self.assertIn("when a distinct translation is available", audio_html)
        self.assertIn('hreflang="zh"', audio_html)
        m_aud = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            audio_html,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m_aud)
        aud_payload = json.loads(m_aud.group(1))
        aud_types = {node.get("@type") for node in aud_payload.get("@graph", [])}
        self.assertEqual(aud_types, {"TechArticle", "FAQPage"})

        zh_audio_path = SITE_DIR / "zh-bilingual-article-audio-commute-ios.html"
        self.assertTrue(zh_audio_path.is_file())
        zh_audio = zh_audio_path.read_text(encoding="utf-8")
        self.assertNotIn("\u2014", zh_audio)
        self.assertNotIn(" \u2013 ", zh_audio)
        self.assertNotRegex(zh_audio, r"transition\s*:\s*all")
        self.assertNotIn("goread.madvincent.app/android", zh_audio)
        self.assertNotIn("goread.madvincent.app/pocket-alternative", zh_audio)
        self.assertNotIn("pending", zh_audio.lower())
        self.assertNotIn("台" + "湾", zh_audio)
        self.assertIn("中国大陆", zh_audio)
        self.assertIn("Google Play 商店页尚未上架", zh_audio)
        self.assertIn('hreflang="en"', zh_audio)
        m_za = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            zh_audio,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m_za)
        za_payload = json.loads(m_za.group(1))
        za_types = {node.get("@type") for node in za_payload.get("@graph", [])}
        self.assertEqual(za_types, {"TechArticle", "FAQPage"})

        fl_path = SITE_DIR / "foreign-language-article-reader-japanese-spanish-ios.html"
        self.assertTrue(fl_path.is_file())
        fl_html = fl_path.read_text(encoding="utf-8")
        self.assertNotIn("\u2014", fl_html)
        self.assertNotIn(" \u2013 ", fl_html)
        self.assertNotRegex(fl_html, r"transition\s*:\s*all")
        self.assertNotIn("goread.madvincent.app/android", fl_html)
        self.assertNotIn("goread.madvincent.app/pocket-alternative", fl_html)
        self.assertNotIn("pending", fl_html.lower())
        self.assertIn("Mainland China cn", fl_html)
        self.assertIn("Google Play not yet live", fl_html)
        self.assertIn("when a distinct translation is available", fl_html)
        self.assertIn("Satori Reader", fl_html)
        self.assertIn("Manabi Reader", fl_html)
        self.assertIn("LingQ", fl_html)
        self.assertIn("GoRead-MOC.md", fl_html)
        m_fl = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            fl_html,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m_fl)
        fl_payload = json.loads(m_fl.group(1))
        fl_types = {node.get("@type") for node in fl_payload.get("@graph", [])}
        self.assertEqual(fl_types, {"TechArticle", "FAQPage"})

    def test_llms_txt_sitemap_and_robots_exist_with_honest_claims(self) -> None:
        llms = (SITE_DIR / "llms.txt").read_text(encoding="utf-8")
        sitemap = (SITE_DIR / "sitemap.xml").read_text(encoding="utf-8")
        robots = (SITE_DIR / "robots.txt").read_text(encoding="utf-8")

        self.assertIn("# GoRead & goread-kit", llms)
        self.assertIn("Not available on the Mainland China (`cn`) App Store", llms)
        self.assertIn("Google Play Store listing is not yet live", llms)
        self.assertNotIn("goread.madvincent.app/android", llms)
        self.assertNotIn("goread.madvincent.app/pocket-alternative", llms)
        self.assertIn("https://zhaojinghao.com/goread-kit/ios-bilingual-read-later-obsidian.html", sitemap)
        self.assertIn("https://zhaojinghao.com/goread-kit/bilingual-article-audio-commute-ios.html", sitemap)
        self.assertIn("https://zhaojinghao.com/goread-kit/zh-bilingual-article-audio-commute-ios.html", sitemap)
        self.assertIn("https://zhaojinghao.com/goread-kit/bilingual-article-audio-commute-ios.html", llms)
        self.assertIn("https://zhaojinghao.com/goread-kit/foreign-language-article-reader-japanese-spanish-ios.html", llms)
        self.assertIn("https://zhaojinghao.com/goread-kit/foreign-language-article-reader-japanese-spanish-ios.html", sitemap)
        self.assertIn("https://zhaojinghao.com/goread-kit/zh-bilingual-article-audio-commute-ios.html", llms)
        self.assertIn("https://zhaojinghao.com/goread-kit/llms.txt", sitemap)
        self.assertIn("Sitemap: https://zhaojinghao.com/goread-kit/sitemap.xml", robots)


if __name__ == "__main__":
    unittest.main()
