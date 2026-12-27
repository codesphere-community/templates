import secrets
from threading import Lock

from flask import Flask, Response, jsonify, render_template, request

from press import fields, print_qr


def create_app(render):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4096
    busy = Lock()

    @app.after_request
    def protect(response):
        response.headers.update({
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; "
                                       "frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
        })
        return response

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.post("/print")
    def generate():
        try:
            url, prompt, seed = fields(request.get_json(silent=True))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        if seed is None:
            seed = secrets.randbelow(2**31)
        if not busy.acquire(blocking=False):
            return jsonify(error="The GPU is busy. Try again shortly."), 429
        try:
            image = render(prompt, seed)
            if image is None:
                return jsonify(error="Image withheld. Try a different prompt."), 422
            png, ink = print_qr(url, image)
            return Response(png, mimetype="image/png",
                            headers={"X-Seed": str(seed), "X-Ink": str(ink)})
        except Exception:
            return jsonify(error="Could not produce a verified print. Check the model and retry."), 503
        finally:
            busy.release()

    return app


if __name__ == "__main__":
    from waitress import serve
    from model import load

    serve(create_app(load()), host="0.0.0.0", port=3000, threads=4, max_request_body_size=4096)
