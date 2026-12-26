"""Compile trusted English HTML into independently addressable editions."""

import copy
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from xml.etree import ElementTree as ET

from lxml import etree, html

from translator import dictionary

ROOT = Path(__file__).resolve().parent
LABELS = {"en": "English", "de": "Deutsch", "es": "Español"}
SKIP = {"script", "style", "code", "pre", "kbd", "samp", "textarea", "svg", "template"}


def slots(element):
    """Yield text and attribute locations. A skipped element's tail still belongs to its parent."""
    if (not isinstance(element.tag, str) or element.tag in SKIP
            or element.get("translate", "").lower() == "no"):
        return
    for name in ("title", "alt", "aria-label", "placeholder"):
        if element.get(name, "").strip():
            yield element, name, element.get(name)
    if "data-language-switch" in element.attrib:
        return
    if element.tag == "meta" and element.get("name", "").lower() == "description" and element.get("content"):
        yield element, "content", element.get("content")
    if element.text and element.text.strip():
        yield element, "text", element.text
    for child in element:
        yield from slots(child)
        if child.tail and child.tail.strip():
            yield child, "tail", child.tail


def render(original, route, lang, labels, words, origin, preview, routes):
    doc = copy.deepcopy(original)
    doc.set("lang", lang)
    for node, kind, raw in slots(doc):
        source = raw.strip()
        replacement = words[source]
        if not isinstance(replacement, str) or not replacement.strip():
            raise ValueError(f"Invalid {lang} correction")
        value = raw.replace(source, replacement, 1)
        if kind in {"text", "tail"}:
            setattr(node, kind, value)
        else:
            node.set(kind, value)

    # Switch only internal page links. Preserve fragments, queries and assets.
    for anchor in doc.xpath("//a[@href]"):
        url = urlsplit(anchor.get("href"))
        if url.scheme or url.netloc or not url.path.startswith("/"):
            continue
        path = url.path.removesuffix("/index.html").rstrip("/") + "/"
        if path in routes:
            anchor.set("href", urlunsplit(("", "", "/" + lang + path, url.query, url.fragment)))

    head = doc.find("head")
    # HTML rel keywords are case-insensitive. Feeds and styles can also be alternates.
    for old in head.findall("link"):
        rel = old.get("rel", "").lower().split()
        media_type = old.get("type", "").partition(";")[0].strip().lower()
        edition = ("alternate" in rel and "hreflang" in old.attrib and "stylesheet" not in rel
                   and media_type in {"", "text/html", "application/xhtml+xml"})
        if "canonical" in rel or edition:
            head.remove(old)
    links = {code: f"/{code}{route}" for code in labels}
    if preview:
        etree.SubElement(head, "meta", name="robots", content="noindex")
    else:
        etree.SubElement(head, "link", rel="canonical", href=origin + links[lang])
        for code, href in {**links, "x-default": links["en"]}.items():
            etree.SubElement(head, "link", rel="alternate", hreflang=code, href=origin + href)
    for switch in doc.xpath("//*[@data-language-switch]"):
        for child in list(switch):
            switch.remove(child)
        switch.text = None
        for code, label in labels.items():
            item = etree.SubElement(switch, "a", href=links[code], lang=code, hreflang=code)
            item.text = label
            if code == lang:
                item.set("aria-current", "page")
    return html.tostring(doc, encoding="utf-8", doctype="<!doctype html>")


def build(root=ROOT, mode="sample", origin="", languages=("de", "es")):
    preview = not origin
    origin = origin.rstrip("/")
    url = urlsplit(origin)
    if not preview and (url.scheme not in {"http", "https"} or not url.hostname or url.path
                        or url.port == 0 or url.username is not None or url.query or url.fragment
                        or any(ch.isspace() for ch in origin)):
        raise ValueError("PUBLIC_ORIGIN must be the absolute site origin")
    if not languages or not set(languages) <= {"de", "es"} or len(set(languages)) != len(languages):
        raise ValueError("Choose de, es or de,es")
    labels = {lang: LABELS[lang] for lang in ("en", *languages)}
    pages = {}
    for file in sorted((root / "pages").rglob("index.html")):
        folder = file.parent.relative_to(root / "pages")
        route = "/" + "".join(f"{p}/" for p in folder.parts)
        if not re.fullmatch(r"/(?:[a-z0-9_-]+/)*", route):
            raise ValueError(f"Use lowercase URL slugs for {route}")
        doc = html.document_fromstring(file.read_text("utf-8"))
        if doc.find("head/title") is None or not doc.xpath("//*[@data-language-switch]"):
            raise ValueError(f"{file.name} needs a title and a language switch")
        pages[route] = doc
    if "/" not in pages:
        raise ValueError("Missing pages/index.html")
    texts = {raw.strip() for doc in pages.values() for _, _, raw in slots(doc)}
    words = dictionary(root, texts, languages, mode)
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        stage = Path(scratch) / "public"
        shutil.copytree(root / "assets", stage / "assets")
        sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
        for route, doc in pages.items():
            for lang in labels:
                target = stage / lang / route.strip("/") / "index.html"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(render(doc, route, lang, labels, words[lang], origin, preview, pages))
                ET.SubElement(ET.SubElement(sitemap, "url"), "loc").text = origin + "/" + lang + route
        if not preview:
            ET.ElementTree(sitemap).write(stage / "sitemap.xml", encoding="utf-8", xml_declaration=True)
        robots = "Allow: /" if preview else f"Allow: /\nSitemap: {origin}/sitemap.xml"
        (stage / "robots.txt").write_text(f"User-agent: *\n{robots}\n", encoding="utf-8")

        # Publish only after all pages render. Keep the last build on any translation failure.
        dest = root / "public"
        previous = Path(scratch) / "previous"
        if dest.exists():
            dest.rename(previous)
        try:
            stage.rename(dest)
        except OSError:
            if previous.exists():
                previous.rename(dest)
            raise
    print(f"Built {len(pages) * len(labels)} pages in {mode} mode")


if __name__ == "__main__":
    build(mode=os.getenv("MODE", "sample"), origin=os.getenv("PUBLIC_ORIGIN", ""),
          languages=tuple(os.getenv("LANGUAGES", "de,es").split(",")))
