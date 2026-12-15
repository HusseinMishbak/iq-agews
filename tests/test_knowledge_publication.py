import csv
import json
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE = ROOT / "agews" / "assets" / "knowledge"


class KnowledgePublicationTests(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads((KNOWLEDGE / "catalog.json").read_text(encoding="utf-8"))

    def test_catalogue_ids_and_required_metadata(self):
        items = self.catalog.get("items", [])
        self.assertGreaterEqual(len(items), 20)
        ids = [item.get("id") for item in items]
        self.assertEqual(len(ids), len(set(ids)), "catalogue IDs must be unique")
        required = [
            "id", "type", "audience", "hazard", "title_ar", "description_ar",
            "language", "review_status", "updated_on", "author", "publisher",
            "sources", "reuse_rights", "author_en", "publisher_en", "sources_en", "reuse_rights_en",
        ]
        for item in items:
            for field in required:
                self.assertIn(field, item, f"{item.get('id')}: missing {field}")
                self.assertIsNotNone(item[field], f"{item.get('id')}: null {field}")
            self.assertIn(item["language"], {"ar", "en", "bilingual"})
            self.assertIn(item["review_status"], {"draft", "external_reference"})
            self.assertTrue(item["sources"], item["id"])
            self.assertTrue(item["reuse_rights"].strip(), item["id"])
            self.assertNotEqual(bool(item.get("path")), bool(item.get("url")), item["id"])

    def test_external_reference_catalogue_has_core_iraq_and_fao_resources(self):
        items = {item["id"]: item for item in self.catalog["items"]}
        self.assertIn("ref-fao-iraq-giews", items)
        self.assertIn("ref-fao-aa-learning", items)
        self.assertEqual(
            items["ref-fao-aa-learning"]["url"],
            "https://elearning.fao.org/course/view.php?id=972",
        )
        self.assertTrue(items["ref-fao-iraq-giews"]["url"].startswith("https://www.fao.org/giews/"))

    def test_catalogue_paths_and_external_links_resolve(self):
        for item in self.catalog["items"]:
            if item.get("path"):
                self.assertTrue((KNOWLEDGE / item["path"]).is_file(), item["path"])
            if item.get("url"):
                self.assertTrue(item["url"].startswith("https://"), item["url"])

    def test_all_csv_templates_are_parseable_and_have_headers(self):
        templates = sorted(KNOWLEDGE.glob("*.csv"))
        self.assertGreaterEqual(len(templates), 27)
        for path in templates:
            with self.subTest(template=path.name):
                with path.open(encoding="utf-8-sig", newline="") as handle:
                    rows = list(csv.reader(handle))
                self.assertTrue(rows, path.name)
                self.assertGreaterEqual(len(rows[0]), 5, path.name)
                self.assertTrue(all(cell.strip() for cell in rows[0]), path.name)

    def test_required_guides_and_print_assets_exist(self):
        names = [
            "index.html", "catalog.json", "knowledge.js", "knowledge.css", "document.js",
            "information-confidence-uncertainty.csv", "warning-bulletin-template.csv",
            "post-event-report-template.csv", "operator-readiness-checklist.csv",
            "governorate-coordinator-checklist.csv", "hazard-warning-action-matrix.csv",
            "user-guide.html", "operator-guide.html", "advanced-analyst-guide.html",
            "governorate-coordinator-guide.html", "technical-methodology.html",
            "anticipatory-action.html", "bulletin-reporting-guide.html", "cap-guide.html",
            "data-governance-troubleshooting.html", "toolkit.html", "brochures.html",
            "drought-factsheet.html", "heat-frost-factsheet.html", "livestock-heat-factsheet.html",
            "dust-flood-factsheet.html", "water-soil-rangeland-factsheet.html",
            "training-pack.html", "faq.html", "glossary.html", "changelog.html", "references.html",
            "user-guide-en.html", "operator-guide-en.html", "technical-methodology-en.html",
            "anticipatory-action-en.html", "faq-en.html", "brochures-en.html", "toolkit-guide-en.html",
        ]
        for name in names:
            self.assertTrue((KNOWLEDGE / name).is_file(), name)


    def test_internal_links_in_all_knowledge_html_resolve(self):
        class LinkParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.hrefs = []
            def handle_starttag(self, tag, attrs):
                for key, value in attrs:
                    if key == "href" and value:
                        self.hrefs.append(value)

        for html_path in sorted(KNOWLEDGE.glob("*.html")):
            parser = LinkParser()
            parser.feed(html_path.read_text(encoding="utf-8"))
            for href in parser.hrefs:
                parsed = urlsplit(href)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                target = (html_path.parent / unquote(parsed.path)).resolve()
                with self.subTest(page=html_path.name, href=href):
                    if parsed.path == "toolkit-templates.zip":
                        report = (ROOT / "agews" / "report.py").read_text(encoding="utf-8")
                        self.assertIn('out / "knowledge" / "toolkit-templates.zip"', report)
                        self.assertIn("zipfile.ZipFile", report)
                        continue
                    self.assertTrue(target.is_file(), f"broken internal link: {html_path.name} -> {href}")

    def test_site_builder_copies_knowledge_assets(self):
        report = (ROOT / "agews" / "report.py").read_text(encoding="utf-8")
        self.assertIn('shutil.copytree(ASSETS / "knowledge", out / "knowledge", dirs_exist_ok=True)', report)

    def test_toolkit_zip_bundle_is_generated_during_build(self):
        report = (ROOT / "agews" / "report.py").read_text(encoding="utf-8")
        toolkit = (KNOWLEDGE / "toolkit.html").read_text(encoding="utf-8")
        self.assertIn("zipfile.ZipFile", report)
        self.assertIn('glob("*.csv")', report)
        self.assertIn('href="toolkit-templates.zip"', toolkit)

    def test_frontend_contains_all_catalogue_filters(self):
        index = (KNOWLEDGE / "index.html").read_text(encoding="utf-8")
        script = (KNOWLEDGE / "knowledge.js").read_text(encoding="utf-8")
        for element_id in ["kb-search", "kb-type", "kb-audience", "kb-hazard", "kb-language", "kb-status", "kb-year"]:
            self.assertIn(f'id="{element_id}"', index)
            self.assertIn(element_id, script)

    def test_main_navigation_and_localisation_include_knowledge(self):
        app = (ROOT / "agews" / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertIn("const MAIN = ['today', 'governorate', 'tasks', 'reference', 'knowledge']", app)
        self.assertIn("V.knowledge =", app)
        self.assertIn('href="knowledge/index.html"', app)
        self.assertIn('href="knowledge/changelog.html"', app)
        for language in ["ar", "en"]:
            strings = json.loads((ROOT / "agews" / "assets" / "i18n" / f"{language}.json").read_text(encoding="utf-8"))
            self.assertIn("knowledge.title", strings)
            self.assertIn("knowledge.brochures", strings)
            self.assertIn("knowledge.training", strings)
            self.assertIn("knowledge.glossary", strings)
            self.assertIn("knowledge.changelog", strings)

    def test_toolkit_page_links_every_csv_template(self):
        import re
        toolkit = (KNOWLEDGE / "toolkit.html").read_text(encoding="utf-8")
        linked = set(re.findall(r'href="([^"]+\.csv)"', toolkit))
        actual = {path.name for path in KNOWLEDGE.glob("*.csv")}
        self.assertEqual(linked, actual, "Every CSV source template must be downloadable from the Toolkit page")


    def test_latest_updates_panel_and_date_filter_exist(self):
        index = (KNOWLEDGE / "index.html").read_text(encoding="utf-8")
        script = (KNOWLEDGE / "knowledge.js").read_text(encoding="utf-8")
        stylesheet = (KNOWLEDGE / "knowledge.css").read_text(encoding="utf-8")
        self.assertIn('id="kb-year"', index)
        self.assertIn('id="kb-latest-list"', index)
        self.assertIn("kb-year", script)
        self.assertIn("kb-latest-list", script)
        self.assertIn(".kb-latest-list", stylesheet)
        for status in ["published", "draft", "under_review", "archived"]:
            self.assertIn(status, index)
            self.assertIn(status, script)


if __name__ == "__main__":
    unittest.main()
