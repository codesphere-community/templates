import http.client
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from xml.etree import ElementTree

import uvicorn
from lxml import html

from build import build
from serve import create_app
from translator import BATCH, dictionary, local_engine, translate_batch


@contextmanager
def translator_stub():
    """Use the real HTTP client against a deterministic loopback endpoint."""
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path == "/redirect/translate":
                self.send_response(307)
                self.send_header("Location", "/translate")
                self.end_headers()
                return
            if self.path != "/translate":
                return self.send_error(404)
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(body)
            translations = [f"{body['target']} {item}" for item in body["q"]]
            data = json.dumps({"translatedText": translations}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            with patch.dict(os.environ, {
                "LT_URL": f"http://127.0.0.1:{server.server_port}",
                "LT_API_KEY": "fake-test-key", "NO_PROXY": "127.0.0.1",
                "no_proxy": "127.0.0.1", "MODEL_REVISION": "test-v1",
            }):
                yield calls
        finally:
            server.shutdown()
            thread.join()


class Editions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "public"
        self.page = self.root / "pages/index.html"
        self.page.parent.mkdir()
        (self.root / "assets").mkdir()
        (self.root / "assets/test.css").write_text("body {color: green}")
        self.page.write_text("""<!doctype html><html lang="en"><head>
            <title>Test</title><meta name="description" content="Demo">
            <link rel="stylesheet" href="/assets/test.css"></head>
            <body><nav data-language-switch></nav><p translate="no">Folio</p>
            <h1 id="top">One story, three languages.</h1><p>Field notes</p>
            <a class="jump" href="#top">How it works</a></body></html>""")
        (self.root / "corrections.json").write_text(json.dumps({
            "de": {"Field notes": "Feldnotizen"}, "es": {"Field notes": "Notas de campo"}}))
        (self.root / "sample.json").write_text(json.dumps({
            "de": {"Test": "Test", "Demo": "Demo", "How it works": "So geht es",
                   "One story, three languages.": "Eine Geschichte, drei Sprachen."},
            "es": {"Test": "Prueba", "Demo": "Demo", "How it works": "Cómo funciona",
                   "One story, three languages.": "Una historia, tres idiomas."}}))

    def expand_page(self):
        # Force two batches per language, independent of the site's editorial copy.
        extra = "".join(f"<p>Segment {i}</p>" for i in range(BATCH))
        self.page.write_text(self.page.read_text().replace("</body>", extra + "</body>"))

    def read(self, lang, path="index.html"):
        return html.document_fromstring((self.out / lang / path).read_text("utf-8"))

    def test_sample_is_standalone_html_with_working_navigation(self):
        titles = {"en": "One story, three languages.", "de": "Eine Geschichte, drei Sprachen.",
                  "es": "Una historia, tres idiomas."}
        with patch("translator.request_json", side_effect=AssertionError("offline")):
            build(self.root)
        for lang in titles:
            doc = self.read(lang)
            self.assertEqual(doc.get("lang"), lang)
            self.assertEqual(doc.findtext(".//h1"), titles[lang])
            self.assertEqual(doc.xpath("//nav/a[@aria-current='page']/@href"), [f"/{lang}/"])
            self.assertEqual(doc.xpath("//nav/a/@href"), [f"/{code}/" for code in titles])
            self.assertEqual(doc.xpath("//meta[@name='robots']/@content"), ["noindex"])
            self.assertFalse(doc.xpath("//script"))
            self.assertFalse(doc.xpath("//link[@rel='canonical' or @hreflang]"))
            self.assertFalse((self.out / "sitemap.xml").exists())
            self.assertIn("Allow: /", (self.out / "robots.txt").read_text())
            for ref in doc.xpath("//img/@src | //link[@rel='stylesheet']/@href"):
                self.assertTrue((self.out / ref.lstrip("/")).is_file())
            for fragment in doc.xpath("//a[starts-with(@href, '#')]/@href"):
                self.assertTrue(doc.xpath("//*[@id=$name]", name=fragment[1:]))

    def test_public_editions_link_to_themselves_and_each_other(self):
        base = "https://journal.example"
        build(self.root, origin=base + "/")
        urls = {code: f"{base}/{code}/" for code in ("en", "de", "es")}
        for lang, url in urls.items():
            doc = self.read(lang)
            self.assertEqual(doc.xpath("//link[@rel='canonical']/@href"), [url])
            alternates = {e.get("hreflang"): e.get("href") for e in doc.xpath("//link[@hreflang]")}
            self.assertEqual(alternates, {**urls, "x-default": urls["en"]})
            self.assertFalse(doc.xpath("//meta[@name='robots']"))
        sitemap = ElementTree.parse(self.out / "sitemap.xml")
        self.assertEqual({e.text for e in sitemap.findall(".//{*}loc")}, set(urls.values()))
        self.assertIn(base + "/sitemap.xml", (self.out / "robots.txt").read_text())

    def test_batch_translation_cache_edits_and_model_changes(self):
        self.expand_page()
        with translator_stub() as requests:
            build(self.root, mode="service")
            first = len(requests)
            self.assertGreater(first, 0)
            for body in requests:
                self.assertEqual(body["source"], "en")
                self.assertIn(body["target"], ["de", "es"])
                self.assertEqual(body["format"], "text")
                self.assertEqual(body["api_key"], "fake-test-key")
                self.assertLessEqual(len(body["q"]), BATCH)
                self.assertNotIn("Field notes", body["q"])
                self.assertNotIn("Folio", body["q"])
            self.assertEqual(self.read("de").findtext(".//h1"), "de One story, three languages.")
            build(self.root, mode="service")
            self.assertEqual(len(requests), first)
            self.page.write_text(self.page.read_text().replace("three languages.", "two editions."))
            build(self.root, mode="service")
            self.assertEqual([b["q"] for b in requests[first:]], [["One story, two editions."]] * 2)
            with patch.dict(os.environ, {"MODEL_REVISION": "test-v2"}):
                build(self.root, mode="service")
                self.assertEqual(len(requests), 2 * first + 2)
        self.assertFalse((self.out / ".translations.sqlite3").exists())
        self.assertNotIn("fake-test-key", (self.out / "es/index.html").read_text())

    def test_corrections_override_cache_without_changing_source(self):
        with translator_stub() as requests:
            build(self.root, mode="service")
            requests.clear()
            path = self.root / "corrections.json"
            edits = json.loads(path.read_text())
            edits["es"]["How it works"] = "Guía rápida"
            path.write_text(json.dumps(edits))
            build(self.root, mode="service")
            self.assertFalse(requests)
        self.assertEqual(self.read("es").findtext(".//a[@class='jump']"), "Guía rápida")
        self.assertEqual(self.read("en").findtext(".//a[@class='jump']"), "How it works")

    def test_nested_page_links_and_exclusions(self):
        folder = self.root / "pages/part-two"
        folder.mkdir()
        (folder / "index.html").write_text("""<html><head><title>Part two</title></head>
          <body><nav data-language-switch></nav>
          <a href="/index.html?from=post#top">Home</a><a href="/part-two">Here</a><a href="https://other.example/">Elsewhere</a>
          <p><code>Secret code</code> Next <span translate="no">Left alone</span></p>
          <script>const x = 1</script><p>Next</p></body></html>""")
        with translator_stub() as requests:
            build(self.root, mode="service", languages=("de",))
            submitted = [value for body in requests for value in body["q"]]
            for value in ("Secret code", "const x = 1", "Left alone"):
                self.assertNotIn(value, submitted)
            self.assertEqual(submitted.count("Next"), 1)
        doc = self.read("de", "part-two/index.html")
        self.assertEqual(doc.xpath("//nav/a/@href"), ["/en/part-two/", "/de/part-two/"])
        self.assertEqual(doc.xpath("//body/a/@href"), ["/de/?from=post#top", "/de/part-two/", "https://other.example/"])
        self.assertEqual(doc.find(".//code").tail, " de Next ")
        self.assertEqual(doc.findtext(".//span"), "Left alone")

    def test_translated_markup_is_rendered_as_text(self):
        with patch("translator.translate_batch", side_effect=lambda e, l, q, k: ["<b>&</b>"] * len(q)):
            with patch.dict(os.environ, {"LT_URL": "https://translator.example"}):
                build(self.root, mode="service")
        self.assertEqual(self.read("de").findtext(".//h1"), "<b>&</b>")
        self.assertFalse(self.read("de").xpath("//b"))

    def test_failure_preserves_the_previous_site_and_rolls_back_cache(self):
        build(self.root)
        self.expand_page()
        old = (self.out / "de/index.html").read_bytes()
        with translator_stub() as requests:
            with patch("translator.translate_batch", side_effect=[["first"] * BATCH, TimeoutError()]):
                with self.assertRaises(TimeoutError):
                    build(self.root, mode="service")
            self.assertEqual((self.out / "de/index.html").read_bytes(), old)
            build(self.root, mode="service")
            self.assertEqual(sum(len(v["q"]) for v in requests), 2 * (BATCH + 4))

    def test_invalid_translation_responses_stop_the_build(self):
        for bad in ([], ["a"], ["a", ""], ["a", None], "unbatched"):
            with self.subTest(bad=bad), patch("translator.request_json", return_value={"translatedText": bad}):
                with self.assertRaises(ValueError):
                    translate_batch("https://translator.example", "de", ["a", "b"])

    def test_rejects_redirects_and_insecure_service_urls(self):
        with translator_stub() as requests:
            with self.assertRaises(HTTPError):
                translate_batch(os.environ["LT_URL"] + "/redirect", "es", ["a"], "fake-test-key")
            self.assertFalse(requests)
        for url in ("http://translator.example", "https://name:pass@example.org", "file:///tmp"):
            with patch.dict(os.environ, {"LT_URL": url}), self.assertRaises(ValueError):
                build(self.root, mode="service")

    def test_local_model_lifecycle_and_cache_only_rebuild(self):
        with patch("translator.subprocess.Popen") as start, patch("translator.request_json") as api:
            start.return_value.poll.return_value = None
            api.side_effect = [[{"code": "en", "targets": ["de"]}], {"translatedText": ["Hallo"]}]
            self.assertEqual(dictionary(self.root, {"Hello"}, ("de",), "local")["de"]["Hello"], "Hallo")
            self.assertIn("en,de", start.call_args.args[0])
            self.assertIn("--update-models", start.call_args.args[0])
            self.assertIn("127.0.0.1", start.call_args.args[0])
            start.return_value.terminate.assert_called_once()
            dictionary(self.root, {"Hello"}, ("de",), "local")
            start.assert_called_once()
            self.assertEqual(api.call_count, 2)

    def test_wrong_model_stops_worker_and_missing_sample_does_not_contact_service(self):
        with patch("translator.subprocess.Popen") as start, patch("translator.request_json", return_value=[]):
            start.return_value.poll.return_value = None
            with self.assertRaises(RuntimeError), local_engine(Path("unused"), ("de",)):
                self.fail("Unexpected model")
            start.return_value.terminate.assert_called_once()
        with patch("translator.request_json", side_effect=AssertionError("offline")), self.assertRaises(ValueError):
            dictionary(self.root, {"New text"}, ("de",), "sample")

    def test_invalid_origin_and_missing_switch(self):
        for value in ("https://journal.example/subdir/", "https://bad host",
                      "https://example.org:xyz", "https://example.org:70000"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build(self.root, origin=value)
        self.page.write_text("<html><title>Hello</title><body>No switch</body></html>")
        with self.assertRaises(ValueError):
            build(self.root)

    def test_static_server_serves_only_the_output(self):
        build(self.root)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            server = uvicorn.Server(uvicorn.Config(
                create_app(self.out), log_level="error", ws="none", lifespan="off"
            ))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                until = time.monotonic() + 5
                while not server.started and time.monotonic() < until:
                    time.sleep(0.01)
                self.assertTrue(server.started)
                for path, code in [
                    ("/", 302), ("/en/", 200), ("/de/", 200), ("/es/", 200),
                    ("/sitemap.xml", 404), ("/robots.txt", 200), ("/assets/test.css", 200),
                    ("/serve.py", 404), ("/corrections.json", 404), ("/.translations.sqlite3", 404),
                    ("/pages/index.html", 404), ("/fr/", 404), ("/translate", 404),
                ]:
                    client = http.client.HTTPConnection(*sock.getsockname(), timeout=3)
                    try:
                        client.request("GET", path)
                        response = client.getresponse()
                        self.assertEqual(response.status, code, path)
                        if path == "/":
                            self.assertEqual(response.getheader("Location"), "/en/")
                        if path == "/de/":
                            self.assertIn("drei Sprachen.", response.read().decode())
                    finally:
                        client.close()
            finally:
                server.should_exit = True
                thread.join(timeout=5)

    def test_failed_local_start_does_not_publish(self):
        build(self.root)
        old = (self.out / "es/index.html").read_bytes()
        with patch("translator.subprocess.Popen") as start:
            start.return_value.poll.return_value = 1
            with self.assertRaisesRegex(RuntimeError, "stopped during startup"):
                build(self.root, mode="local")
        self.assertEqual((self.out / "es/index.html").read_bytes(), old)

    def test_imported_metadata_uses_case_insensitive_names_and_rel_tokens(self):
        links = """
            <link rel=" CANONICAL " href="https://old.example/">
            <link rel="Alternate" hreflang="fr" href="https://old.example/fr/">
            <link rel="alternate stylesheet" hreflang="en" href="/assets/theme.css" title="Test">
            <link rel="alternate" hreflang="en" type="application/rss+xml" href="/feed.xml">
        """
        source = self.page.read_text().replace('name="description" content="Demo"',
                                               'name="Description" content="Field notes"')
        self.page.write_text(source.replace("</head>", links + "</head>"))
        for origin in ("", "https://blog.example"):
            with self.subTest(origin=origin):
                build(self.root, origin=origin)
                doc = self.read("de")
                hrefs = doc.xpath("//head/link/@href")
                self.assertFalse(any(h.startswith("https://old.example/") for h in hrefs))
                self.assertIn("/assets/theme.css", hrefs)
                self.assertIn("/feed.xml", hrefs)
                self.assertEqual(doc.xpath("//link[@rel='canonical']/@href"),
                                 [origin + "/de/"] if origin else [])
                self.assertEqual(doc.xpath("//meta[@name='Description']/@content"), ["Feldnotizen"])

    def test_old_metadata_is_replaced_and_new_editions_remove_obsolete_routes(self):
        old = '<link rel="canonical" href="https://old.example/">'
        self.page.write_text(self.page.read_text().replace("</head>", old + "</head>"))
        build(self.root, origin="https://blog.example")
        self.assertTrue((self.out / "es/index.html").exists())
        build(self.root, origin="https://blog.example", languages=("de",))
        self.assertFalse((self.out / "es/index.html").exists())
        self.assertEqual(self.read("de").xpath("//link[@rel='canonical']/@href"),
                         ["https://blog.example/de/"])
        self.assertNotIn("/es/", (self.out / "sitemap.xml").read_text())
