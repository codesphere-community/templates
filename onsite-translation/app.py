import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from flask import Flask, Response, abort, redirect, request

from site_translation import Edition, TranslatorUnavailable

ROOT = Path(__file__).parent


def create_app(root=ROOT, **options):
    app = Flask(__name__, static_folder=str(root / "static"), static_url_path="/static")
    origin = os.getenv("PUBLIC_ORIGIN", "").rstrip("/")
    parsed = urlsplit(origin)
    if origin and (parsed.scheme not in ("http", "https") or not parsed.hostname
                   or parsed.username or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("Set PUBLIC_ORIGIN to the public scheme and hostname only")
    runtime = root / ".runtime"
    runtime.mkdir(exist_ok=True)
    edition = Edition(runtime / "translations.db", **options)

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'self'; object-src 'none'; base-uri 'none'"
        if not origin or request.args or response.status_code >= 400:
            response.headers["X-Robots-Tag"] = "noindex"
        return response

    @app.get("/")
    def index():
        return redirect("/en/", code=301)

    @app.get("/<any(en,es):language>/")
    def page(language):
        try:
            review = json.loads((root / "reviews.json").read_text(encoding="utf-8")) if language == "es" else {}
            output, sent = edition.render((root / "article.html").read_text(encoding="utf-8"),
                                          language, origin, review, request.args.get("compare") == "1")
        except (TranslatorUnavailable, json.JSONDecodeError):
            return ('<!doctype html><html lang="es"><title>Traducción no disponible</title>'
                    '<p>La traducción no está disponible. <a href="/en/">Leer en inglés</a></p></html>',
                    503, {"Retry-After": "30", "Cache-Control": "no-store"})
        response = Response(output, content_type="text/html; charset=utf-8")
        response.headers["X-Translated-Segments"] = str(sent)
        response.cache_control.no_cache = True
        response.add_etag()
        return response.make_conditional(request)

    @app.get("/robots.txt")
    def robots():
        sitemap = f"Sitemap: {origin}/sitemap.xml\n" if origin else ""
        return Response("User-agent: *\nAllow: /\n" + sitemap, mimetype="text/plain")

    @app.get("/sitemap.xml")
    def sitemap():
        if not origin:
            abort(404)
        entries = "".join(f"<url><loc>{escape(origin)}/{code}/</loc></url>" for code in ("en", "es"))
        return Response('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                        + entries + '</urlset>', mimetype="application/xml")

    return app
