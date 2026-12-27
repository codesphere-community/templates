"""Translate opt-in text from a trusted local document. No request-supplied URLs or text."""
from contextlib import closing
from http.client import HTTPConnection, HTTPException
import json
import os
import sqlite3
from threading import Lock

from bs4 import BeautifulSoup


class TranslatorUnavailable(Exception):
    pass


def translate_batch(segments, terms):
    connection = HTTPConnection("127.0.0.1", int(os.getenv("LT_PORT", "5197")), timeout=30)
    payload = json.dumps({"q": segments, "source": "en", "target": "es",
                          "format": "text", "glossary": terms})
    try:
        connection.request("POST", "/translate", payload, {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise TranslatorUnavailable
        translated = json.loads(response.read())["translatedText"]
        if (not isinstance(translated, list) or len(translated) != len(segments)
                or any(not isinstance(s, str) or not s.strip() for s in translated)):
            raise TranslatorUnavailable
        return translated
    except (OSError, HTTPException, ValueError, TypeError, KeyError) as err:
        raise TranslatorUnavailable from err
    finally:
        connection.close()


class Edition:
    def __init__(self, database, engine=translate_batch):
        self.database = database
        self.engine = engine
        self.lock = Lock()  # One Gunicorn worker. Concurrent cold requests share a batch.
        with closing(sqlite3.connect(database)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS translations (
                namespace TEXT, source TEXT, target TEXT, PRIMARY KEY (namespace, source)
            )""")

    def lookup(self, strings, review):
        terms = review["terms"]
        key = json.dumps(["en", "es", os.getenv("MODEL_REVISION", "1"), terms], sort_keys=True)
        values = {}
        missing = []
        with self.lock, closing(sqlite3.connect(self.database)) as db:
            for text in dict.fromkeys(strings):
                if text in review["corrections"]:
                    values[text] = review["corrections"][text]
                    continue
                row = db.execute("SELECT target FROM translations WHERE namespace=? AND source=?",
                                 (key, text)).fetchone()
                if row:
                    values[text] = row[0]
                else:
                    missing.append(text)
            if missing:
                new = self.engine(missing, terms)
                with db:
                    db.executemany("INSERT OR REPLACE INTO translations VALUES (?,?,?)",
                                   [(key, s, t) for s, t in zip(missing, new)])
                values.update(zip(missing, new))
        return values, len(missing)

    def render(self, html, language, origin, review, compare=False):
        page = BeautifulSoup(html, "html.parser")
        page.html["lang"] = language
        spanish = language == "es"
        sent = 0
        if spanish:
            fields = []
            for node in page.select("[data-i18n]"):
                if node.find_parent(attrs={"translate": "no"}) or node.get("translate") == "no":
                    continue
                attr = node["data-i18n"]
                if attr not in ("", "alt", "content", "aria-label", "title"):
                    raise ValueError(f"Unsupported translation attribute: {attr}")
                if not attr and (node.find(True) or node.name in ("style", "script")):
                    raise ValueError("Mark individual plain-text elements")
                original = (node[attr] if attr else node.get_text()).strip()
                if original:
                    fields.append((node, attr, original))
            mapping, sent = self.lookup([text for _, _, text in fields], review)
            for node, attr, original in fields:
                if attr:
                    node[attr] = mapping[original]
                else:
                    node.string = mapping[original]  # Escaped as text, never parsed as markup.
                if compare and node.name == "p" and not attr:
                    note = page.new_tag("small", lang="en", attrs={"class": "source"})
                    note.string = original
                    node.insert_after(note)

        nav = page.select_one("[data-languages]")
        nav.clear()
        nav["aria-label"] = "Idioma" if spanish else "Language"
        for code, label in (("en", "English"), ("es", "Español")):
            link = page.new_tag("a", href=f"/{code}/", lang=code, hreflang=code)
            if code == language:
                link["aria-current"] = "page"
            link.string = label
            nav.append(link)
        toggle = page.select_one("[data-compare]")
        if toggle and spanish:
            toggle["href"] = "/es/" if compare else "/es/?compare=1"
            toggle.string = "Ocultar el original" if compare else "Comparar con el original"
        elif toggle:
            toggle.decompose()

        for old in page.select('link[rel="canonical"], link[rel="alternate"][hreflang]'):
            old.decompose()
        page.head.append(page.new_tag("link", rel="canonical", href=f"{origin}/{language}/"))
        for code, path in (("en", "en"), ("es", "es"), ("x-default", "en")):
            page.head.append(page.new_tag("link", rel="alternate", hreflang=code,
                                          href=f"{origin}/{path}/"))
        return str(page), sent
