"""Serve one model per process. Requests do not contain executable commands."""
import os
from threading import Lock
from time import perf_counter

from flask import Flask, jsonify, request
from waitress import serve

from engine import Engine, MODEL


def create_app(engine):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    busy = Lock()

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/health")
    def health():
        return jsonify(model=MODEL, busy=busy.locked())

    @app.errorhandler(413)
    def too_big(_):
        return jsonify(error="Send a smaller snippet."), 413

    @app.post("/complete")
    def complete():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Send a JSON object."), 400
        left = data.get("prefix")
        right = data.get("suffix")
        limit = data.get("limit", 32)
        if not isinstance(left, str) or not isinstance(right, str):
            return jsonify(error="Prefix and suffix must be text."), 400
        if not (left + right).strip():
            return jsonify(error="Leave some code around the cursor."), 400
        if len(left) + len(right) > 12000:
            return jsonify(error="Use up to 12,000 characters of context."), 413
        if type(limit) is not int or not 1 <= limit <= 64:
            return jsonify(error="Choose a length from 1 to 64 tokens."), 400
        if not busy.acquire(blocking=False):
            return jsonify(error="The model is busy. Try again shortly."), 429
        try:
            start = perf_counter()
            text = engine.complete(left, right, limit)
            return jsonify(text=text, ms=round((perf_counter() - start) * 1000))
        except Exception:
            # Avoid logging user code in exception messages.
            return jsonify(error="Inference failed. Check the workspace model and RAM."), 500
        finally:
            busy.release()

    return app


if __name__ == "__main__":
    serve(create_app(Engine()), host=os.getenv("HOST", "127.0.0.1"),
          port=int(os.getenv("PORT", "3000")), threads=4, max_request_body_size=65537)
