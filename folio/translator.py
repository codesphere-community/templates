"""Build-time translation only. No public translate proxy or browser credentials."""

import json
import os
import socket
import sqlite3
import subprocess
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

LOOPBACK = {"localhost", "127.0.0.1", "::1"}
BATCH = 12


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_json(url, payload=None, timeout=60):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(url, data, {"Content-Type": "application/json"})
    # Never forward a page or an API key to a redirect destination.
    handlers = [NoRedirect]
    if urlsplit(url).hostname in LOOPBACK:
        handlers.append(ProxyHandler({}))
    with build_opener(*handlers).open(request, timeout=timeout) as response:
        return json.load(response)


def translate_batch(endpoint, lang, texts, key=""):
    body = {"q": texts, "source": "en", "target": lang, "format": "text"}
    if key:
        body["api_key"] = key
    result = request_json(endpoint + "/translate", body).get("translatedText")
    if (not isinstance(result, list) or len(result) != len(texts)
            or not all(isinstance(x, str) and x.strip() for x in result)):
        raise ValueError(f"Invalid translation batch for {lang}")
    return result


@contextmanager
def local_engine(binary, languages):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    address = f"http://127.0.0.1:{port}"
    process = subprocess.Popen([
        str(binary), "--host", "127.0.0.1", "--port", str(port),
        "--update-models", "--load-only", ",".join(["en", *languages]),
        "--disable-web-ui", "--disable-files-translation",
    ])
    try:
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("LibreTranslate stopped during startup")
            try:
                available = request_json(address + "/languages", timeout=2)
            except (URLError, TimeoutError):
                time.sleep(1)
                continue
            targets = next((x["targets"] for x in available if x["code"] == "en"), [])
            if not set(languages).issubset(targets):
                raise RuntimeError("Install the requested English translation models")
            break
        else:
            raise TimeoutError("LibreTranslate did not start within 15 minutes")
        yield address
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def dictionary(root: Path, texts, languages, mode):
    """Corrections win over both cached and newly translated segments."""
    edits = json.loads((root / "corrections.json").read_text("utf-8"))
    results = {"en": {text: text for text in texts}}
    for lang in languages:
        results[lang] = dict(edits.get(lang, {}))
    if mode == "sample":
        sample = json.loads((root / "sample.json").read_text("utf-8"))
        for lang in languages:
            results[lang] = {**sample.get(lang, {}), **results[lang]}
            if not texts.issubset(results[lang]):
                raise ValueError(f"Missing {lang} sample copy. Use local or service mode.")
        return results

    if mode not in {"local", "service"}:
        raise ValueError("MODE must be sample, local or service")
    endpoint = "local" if mode == "local" else os.getenv("LT_URL", "").rstrip("/")
    parts = urlsplit(endpoint)
    if mode == "service":
        allowed = parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOOPBACK)
        if (not allowed or not parts.hostname or parts.username is not None or parts.port == 0
                or parts.query or parts.fragment or any(ch.isspace() for ch in endpoint)):
            raise ValueError("LT_URL needs HTTPS or loopback HTTP and no embedded credentials")
    model = os.getenv("MODEL_REVISION", "1")
    key = os.getenv("LT_API_KEY", "") if mode == "service" else ""
    cache = sqlite3.connect(root / ".translations.sqlite3")
    try:
        cache.execute("""CREATE TABLE IF NOT EXISTS memory (
            endpoint TEXT, model TEXT, language TEXT, source TEXT, translation TEXT,
            PRIMARY KEY(endpoint, model, language, source))""")
        pending = {}
        for lang in languages:
            missing = []
            for text in sorted(texts.difference(results[lang])):
                row = cache.execute(
                    "SELECT translation FROM memory WHERE endpoint=? AND model=? "
                    "AND language=? AND source=?", (endpoint, model, lang, text)
                ).fetchone()
                if row:
                    results[lang][text] = row[0]
                else:
                    missing.append(text)
            if missing:
                pending[lang] = missing

        engine = nullcontext(endpoint)
        if mode == "local" and pending:
            engine = local_engine(root / ".translator/bin/libretranslate", languages)
        with engine as address, cache:
            for lang, missing in pending.items():
                for offset in range(0, len(missing), BATCH):
                    batch = missing[offset:offset + BATCH]
                    translated = translate_batch(address, lang, batch, key)
                    results[lang].update(zip(batch, translated, strict=True))
                    cache.executemany("INSERT OR REPLACE INTO memory VALUES (?, ?, ?, ?, ?)",
                                      [(endpoint, model, lang, src, dst)
                                       for src, dst in zip(batch, translated, strict=True)])
        print(f"{sum(map(len, pending.values()))} segments sent to LibreTranslate")
        return results
    finally:
        cache.close()
