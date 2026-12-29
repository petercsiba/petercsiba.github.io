#!/usr/bin/env python3
import unittest

from bs4 import BeautifulSoup

import migrate_csip as migration


class MigrationTests(unittest.TestCase):
    def test_normalize_original_unwraps_wayback(self):
        self.assertEqual(
            migration.normalize_original(
                "https://web.archive.org/web/20251018231518im_/http://www.csip.sk/wp-content/uploads/2017/12/shasta.jpg"
            ),
            "http://www.csip.sk/wp-content/uploads/2017/12/shasta.jpg",
        )

    def test_dated_output_path(self):
        self.assertEqual(
            migration.output_path(migration.LATEST_POST),
            "2017/12/16/ako-dalej-po-troch-rokoch-v-pupku-technologii/",
        )
        self.assertEqual(
            migration.output_path("http://www.csip.sk/2011/05/04/tazup-%e2%80%93-file-sharing/"),
            "2011/05/04/tazup-file-sharing/",
        )

    def test_rewrite_preserves_fragments_and_external_schemes(self):
        soup = BeautifulSoup(
            '<div><a id="one" href="#one">Fragment</a>'
            '<a href="http://www.csip.sk/2017/12/16/ako-dalej-po-troch-rokoch-v-pupku-technologii/#work">Post</a>'
            '<a href="mailto:email@petercsiba.com">Email</a></div>',
            "html.parser",
        )
        content = soup.div
        aliases = {migration.LATEST_POST: "/" + migration.output_path(migration.LATEST_POST)}
        migration.rewrite_links(content, aliases, {}, migration.LATEST_POST)
        links = content.find_all("a")
        self.assertEqual(links[0]["href"], "#one")
        self.assertEqual(links[1]["href"], "/" + migration.output_path(migration.LATEST_POST) + "#work")
        self.assertEqual(links[2]["href"], "mailto:email@petercsiba.com")

    def test_image_candidates_prefer_original_and_keep_resize_fallback(self):
        soup = BeautifulSoup(
            '<div><a href="http://www.csip.sk/wp-content/uploads/2017/12/photo.jpg">'
            '<img src="http://www.csip.sk/wp-content/uploads/2017/12/photo-250x188.jpg" '
            'srcset="http://www.csip.sk/wp-content/uploads/2017/12/photo-250x188.jpg 250w, '
            'http://www.csip.sk/wp-content/uploads/2017/12/photo-1024x768.jpg 1024w">'
            '</a></div>',
            "html.parser",
        )
        candidates = migration.image_candidates(soup.img, migration.LATEST_POST)
        self.assertEqual(candidates[0], "http://www.csip.sk/wp-content/uploads/2017/12/photo.jpg")
        self.assertIn("http://www.csip.sk/wp-content/uploads/2017/12/photo-1024x768.jpg", candidates)
        self.assertEqual(candidates[-1], "http://www.csip.sk/wp-content/uploads/2017/12/photo-250x188.jpg")

    def test_clean_content_removes_wordpress_chrome_but_keeps_srcset(self):
        soup = BeautifulSoup(
            '<div><p>Text</p><p>&nbsp;</p><a class="more-link" href="#">More</a>'
            '<img src="photo.jpg" srcset="photo.jpg 800w"><script>alert(1)</script></div>',
            "html.parser",
        )
        migration.clean_content(soup.div)
        self.assertEqual(len(soup.find_all("p")), 1)
        self.assertIsNone(soup.find("script"))
        self.assertIsNone(soup.find("a"))
        self.assertTrue(soup.img.has_attr("srcset"))

    def test_index_interleaves_legacy_entries(self):
        entries = [
            {"path": "2014/12/05/panko-vyletik/", "title": "Pánko výletík", "kind": "Blog", "date": "2014-12-05", "sort_date": "2014-12-05", "index": True},
            {"path": "studium/diplomova-praca/", "title": "Master Thesis – Bidirectional Neural Networks", "kind": "Studies", "date": "Jun 2014", "sort_date": "2014-06-30", "index": True},
            {"path": "2014/01/01/old/", "title": "Older", "kind": "Blog", "date": "2014-01-01", "sort_date": "2014-01-01", "index": True},
        ]
        output = migration.render_index(entries)
        self.assertLess(output.index("Pánko výletík"), output.index("Master Thesis"))
        self.assertLess(output.index("Master Thesis"), output.index("Older"))
        self.assertIn("Jun 2014", output)
        self.assertIn("Studies", output)

    def test_legacy_aliases_do_not_require_original_url(self):
        entries = [{"path": "studium/example/", "source_url": "http://www.csip.sk/?page_id=123"}]
        aliases = migration.internal_aliases(entries)
        self.assertEqual(aliases["http://www.csip.sk/?page_id=123"], "/studium/example/")

    def test_asset_prefix_supports_direct_file_opening(self):
        self.assertEqual(migration.asset_prefix({"path": "2017/12/16/example/"}), "../../../../")
        self.assertEqual(migration.asset_prefix({"path": "projekty/gsvm/"}), "../../")
        self.assertEqual(migration.asset_prefix({"path": "studium/"}), "../")

    def test_content_for_selects_the_correct_monthly_article(self):
        soup = BeautifulSoup(
            '<main><article id="post-1"><div class="entry-content">First</div></article>'
            '<article id="post-2"><div class="entry-content">Second</div></article></main>',
            "html.parser",
        )
        entry = {"kind": "Blog", "post_id": "2"}
        self.assertEqual(migration.content_for(entry, soup).get_text(strip=True), "Second")


    def test_featured_interview_content_and_links(self):
        blocks = migration.featured_blocks()
        self.assertTrue(blocks[0].startswith("After building infrastructure at Google"))
        self.assertIn("## The Reality of EHR Interoperability", blocks)
        self.assertGreater(len(blocks), 40)
        card = migration.featured_card_html()
        self.assertIn("⭐", card)
        self.assertIn("Featured interview", card)
        for label, url in migration.FEATURED["links"]:
            self.assertIn(label, card)
            self.assertIn(url, card)


    def test_featured_selected_redlines_and_kept_items(self):
        source = (migration.ROOT / migration.FEATURED["source"]).read_text(encoding="utf-8")
        for forbidden in [
            "scarred those relationships",
            "RPA",
            "computer-use workarounds",
            "around 40 orthopedic clinics",
            "banana cake",
            "zero outages",
            "Redox",
            "handle the triage",
            "75% delivers the commercial value",
            "high stakes are just another constraint",
        ]:
            self.assertNotIn(forbidden, source)
        for kept in [
            "charging anywhere from a few cents to $2 per API call",
            "100% unified",
            "the volatility was just too much",
            "guardrails—the “harness”—are airtight",
            "about 15 EHRs",
        ]:
            self.assertIn(kept, source)
        self.assertIn("a lot of orthopedic clinics", source)
        self.assertIn("Trust is not a feature you add after the technology. It is the product:", source)


if __name__ == "__main__":
    unittest.main()
