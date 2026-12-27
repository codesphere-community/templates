import hmac
from flask import Flask, jsonify, request

from .store import VersionConflict, connection, ingest


def create_app(path, token):
    if not token or len(token) < 24 or not token.isascii() or any(c.isspace() for c in token):
        raise ValueError("Set BLOG_TOKEN to at least 24 non-space ASCII characters")
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 1_000_000

    @app.before_request
    def authenticate():
        if request.path != "/health":
            given = request.headers.get("Authorization", "").encode()
            if not hmac.compare_digest(given, f"Bearer {token}".encode()):
                return jsonify(error="Unauthorized"), 401

    @app.get("/health")
    def health():
        with connection(path) as db:
            revision, indexed = db.execute("SELECT revision, indexed FROM corpus").fetchone()
        return jsonify(pending=revision != indexed)

    @app.post("/posts")
    def receive():
        try:
            post = request.get_json()
            with connection(path, write=True) as db:
                state = ingest(db, post)
        except VersionConflict as exc:
            return jsonify(error=str(exc)), 409
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(id=post["id"], status=state), 202 if state == "queued" else 200

    @app.get("/posts/<post_id>/keywords")
    def keywords(post_id):
        with connection(path) as db:
            post = db.execute("SELECT version, title FROM posts WHERE id=?", (post_id,)).fetchone()
            if not post:
                return jsonify(error="Unknown post"), 404
            revision, indexed = db.execute("SELECT revision, indexed FROM corpus").fetchone()
            if revision != indexed:
                return jsonify(id=post_id, version=post[0], status="pending"), 202, {"Retry-After": "1"}
            rows = db.execute(
                "SELECT word, score FROM keywords WHERE post_id=? ORDER BY score DESC, word", (post_id,),
            ).fetchall()
        return jsonify(
            id=post_id, version=post[0], title=post[1], revision=revision,
            keywords=[{"word": word, "score": score} for word, score in rows],
        )

    return app
