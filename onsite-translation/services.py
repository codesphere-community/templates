"""Own both processes, including shutdown when either exits or Codesphere sends SIGTERM."""
import json
import os
import signal
import subprocess
import sys
import time
from http.client import HTTPConnection, HTTPException

from site_translation import translate_batch


def wait_ready(process, port):
    for _ in range(180):
        if process.poll() is not None:
            raise RuntimeError("LibreTranslate exited during startup")
        connection = HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            connection.request("GET", "/languages")
            languages = json.loads(connection.getresponse().read())
            if any(row["code"] == "en" and "es" in row["targets"] for row in languages):
                return
        except (OSError, HTTPException, ValueError):
            pass
        finally:
            connection.close()
        time.sleep(0.5)
    raise RuntimeError("No English to Spanish model. Run the prepare stage again.")


def main(test):
    children = []
    port = int(os.getenv("LT_PORT", "5197"))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        children.append(subprocess.Popen([
            "libretranslate", "--host", "127.0.0.1", "--port", str(port),
            "--load-only", "en,es", "--threads", "2",
            "--disable-web-ui", "--disable-files-translation",
        ]))
        wait_ready(children[0], port)
        if test:
            result = translate_batch(["The blue hour", "The sun sets over the mountains."],
                                     {"blue hour": "hora azul"})
            if "hora azul" not in result[0].lower() or "montañas" not in result[1].lower():
                raise RuntimeError(f"Unexpected translation: {result!r}")
            print("English → Spanish model passed:", result)
            return
        bind = os.getenv("WEB_HOST", "0.0.0.0")
        web_port = int(os.getenv("PORT", "3000"))
        children.append(subprocess.Popen([
            "gunicorn", "--workers", "1", "--threads", "4", "--timeout", "90",
            "--bind", f"{bind}:{web_port}", "app:create_app()",
        ]))
        while all(p.poll() is None for p in children):
            time.sleep(0.5)
        raise RuntimeError("A service stopped unexpectedly")
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    main(sys.argv[1] == "test")
