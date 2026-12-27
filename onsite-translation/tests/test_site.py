from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from app import ROOT, create_app
from site_translation import TranslatorUnavailable, translate_batch


class TranslationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name in ("article.html", "reviews.json"):
            shutil.copy(ROOT / name, self.root)
        self.article = self.root / "article.html"
        self.reviews = self.root / "reviews.json"
        self.calls = []
        env = patch.dict(os.environ, PUBLIC_ORIGIN="https://photo.example", MODEL_REVISION="1")
        env.start()
        self.addCleanup(env.stop)
        self.client = self.new_client()

    def engine(self, strings, terms):
        self.calls.append((strings, terms))
        return ["ES " + s for s in strings]

    def new_client(self):
        return create_app(self.root, engine=self.engine).test_client()

    def edit(self, old, new):
        self.article.write_text(self.article.read_text().replace(old, new))

    def test_navigation_and_source_need_no_script_or_model(self):
        self.assertEqual(self.client.get("/").location, "/en/")
        source = BeautifulSoup(self.client.get("/en/").get_data(as_text=True), "html.parser")
        self.assertIsNone(source.script)
        self.assertEqual(source.select_one("nav [aria-current]")["lang"], "en")
        self.assertEqual(source.select_one("nav a[lang=es]")["href"], "/es/")
        self.assertEqual(self.calls, [])

    def test_permanent_translated_url_and_reciprocal_links(self):
        for lang in ("en", "es"):
            response = self.client.get(f"/{lang}/", headers={"Host": "other.example"})
            doc = BeautifulSoup(response.get_data(as_text=True), "html.parser")
            self.assertEqual(doc.html["lang"], lang)
            self.assertEqual(doc.select_one('link[rel=canonical]')["href"], f"https://photo.example/{lang}/")
            self.assertEqual({a["hreflang"] for a in doc.select("head link[hreflang]")},
                             {"en", "es", "x-default"})
            self.assertEqual(doc.title.string, doc.h1.string)
        self.assertTrue(doc.img["alt"].startswith("ES "))
        self.assertTrue(doc.select_one('meta[name=description]')["content"].startswith("ES "))
        self.assertEqual(doc.select_one("figcaption span").string, "Estudio del lago")
        self.assertEqual(self.calls[0][0].count("Photographing the blue hour"), 1)
        self.assertNotIn("Lake study", self.calls[0][0])
        self.assertNotIn("Afterlight", self.calls[0][0])
        self.assertEqual(self.calls[0][1], {"blue hour": "hora azul"})

    def test_compare_view_and_etag(self):
        first = self.client.get("/es/")
        compared = self.client.get("/es/?compare=1")
        self.assertIn('class="source" lang="en"', compared.get_data(as_text=True))
        self.assertEqual(compared.headers["X-Robots-Tag"], "noindex")
        self.assertNotEqual(compared.headers["ETag"], first.headers["ETag"])
        cached = self.client.get("/es/", headers={"If-None-Match": first.headers["ETag"]})
        self.assertEqual(cached.status_code, 304)
        self.assertEqual(len(self.calls), 1)

    def test_persistence_and_surgical_refresh(self):
        self.client.get("/es/")
        self.assertEqual(self.new_client().get("/es/").headers["X-Translated-Segments"], "0")
        self.edit("Lake study", "View from the jetty")
        refreshed = self.client.get("/es/")
        self.assertEqual(self.calls[-1][0], ["View from the jetty"])
        self.assertNotIn("Estudio del lago", refreshed.get_data(as_text=True))

    def test_editor_changes_override_the_cache_without_a_restart(self):
        self.client.get("/es/")
        review = json.loads(self.reviews.read_text())
        review["corrections"]["Photographing the blue hour"] = "Fotos al anochecer"
        self.reviews.write_text(json.dumps(review))
        changed = self.client.get("/es/").get_data(as_text=True)
        self.assertIn("Fotos al anochecer", changed)
        self.assertEqual(len(self.calls), 1)
        review["terms"]["tripod"] = "trípode"
        self.reviews.write_text(json.dumps(review))
        self.client.get("/es/")
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn("Photographing the blue hour", self.calls[-1][0])

    def test_new_model_revision_refreshes_machine_translations(self):
        self.client.get("/es/")
        with patch.dict(os.environ, MODEL_REVISION="2"):
            self.client.get("/es/")
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[0][0], self.calls[1][0])

    def test_shared_worker_coalesces_cold_requests(self):
        app = create_app(self.root, engine=self.engine)
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(lambda _: app.test_client().get("/es/"), range(4)))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(sum(r.headers["X-Translated-Segments"] == "0" for r in responses), 3)

    def test_only_known_pages_and_assets_are_public(self):
        for path in ("/fr/", "/reviews.json", "/.runtime/translations.db", "/translate", "/static/../reviews.json"):
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.post("/translate", json={"q": "unknown"}).status_code, 404)
        self.assertEqual(self.calls, [])

    def test_full_cache_survives_engine_failure_and_misses_return_retryable_status(self):
        def offline(*args):
            raise TranslatorUnavailable
        cold = create_app(self.root, engine=offline).test_client()
        response = cold.get("/es/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["Retry-After"], "30")
        self.assertIn('href="/en/"', response.get_data(as_text=True))
        self.assertEqual(cold.get("/en/").status_code, 200)
        self.client.get("/es/")
        self.assertEqual(cold.get("/es/").status_code, 200)
        self.edit("Lake study", "Another lake")
        self.assertEqual(cold.get("/es/").status_code, 503)

    def test_escaped_output_and_translate_no(self):
        self.edit("<article>", '<article><div translate="no"><p data-i18n>private label</p></div>')
        def inject(strings, terms):
            self.assertNotIn("private label", strings)
            return ['<script>alert("x")</script>'] * len(strings)
        raw = create_app(self.root, engine=inject).test_client().get("/es/").get_data(as_text=True)
        self.assertNotIn("<script>", raw)
        self.assertIn("&lt;script&gt;", raw)
        self.assertIn("private label", raw)

    def test_sitemap_and_preview(self):
        sitemap = ElementTree.fromstring(self.client.get("/sitemap.xml").data)
        self.assertEqual([item[0].text for item in sitemap],
                         ["https://photo.example/en/", "https://photo.example/es/"])
        with patch.dict(os.environ, PUBLIC_ORIGIN=""):
            preview = self.new_client()
            self.assertEqual(preview.get("/sitemap.xml").status_code, 404)
            self.assertEqual(preview.get("/en/").headers["X-Robots-Tag"], "noindex")

    def test_invalid_translator_responses_are_rejected(self):
        with patch("site_translation.HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            for data in (b"broken", b"{}", b'{"translatedText":"single"}',
                         b'{"translatedText":["  "]}', b'{"translatedText":["uno","dos"]}'):
                with self.subTest(data=data), self.assertRaises(TranslatorUnavailable):
                    response.read.return_value = data
                    translate_batch(["one"], {})
            response.status = 503
            with self.assertRaises(TranslatorUnavailable):
                translate_batch(["one"], {})
