"""One durable, revisioned corpus. Pending revisions survive process restarts."""
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class VersionConflict(ValueError):
    pass


@contextmanager
def connection(path, *, write=False):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        db.close()  # Also rolls back an unfinished transaction.


def initialize(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with connection(path, write=True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS corpus (
            singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
            revision INTEGER NOT NULL, indexed INTEGER NOT NULL
        )""")
        db.execute("INSERT OR IGNORE INTO corpus VALUES (1, 0, 0)")
        db.execute("""CREATE TABLE IF NOT EXISTS posts (
            id TEXT PRIMARY KEY, version INTEGER NOT NULL,
            title TEXT NOT NULL, content TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS keywords (
            post_id TEXT REFERENCES posts(id), word TEXT NOT NULL,
            score REAL NOT NULL, PRIMARY KEY(post_id, word)
        )""")


def validate(post):
    if not isinstance(post, dict) or set(post) != {"id", "version", "title", "content"}:
        raise ValueError("Expected id, version, title and content")
    if not isinstance(post["id"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", post["id"]):
        raise ValueError("Use a stable id of 1–100 letters, digits, hyphens or underscores")
    if type(post["version"]) is not int or not 1 <= post["version"] <= 2**53 - 1:
        raise ValueError("Expected a positive, JavaScript-safe integer version")
    for field, limit in (("title", 500), ("content", 200_000)):
        value = post[field]
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"Expected a non-empty {field} up to {limit} characters")
        value.encode("utf-8")


def ingest(db, post):
    """Return unchanged for a retry and ignore out-of-order older deliveries."""
    validate(post)
    row = db.execute("SELECT version, title, content FROM posts WHERE id = ?", (post["id"],)).fetchone()
    if row:
        if post["version"] < row[0]:
            return "stale"
        if post["version"] == row[0]:
            if row[1:] != (post["title"], post["content"]):
                raise VersionConflict("Content changed without a version increase")
            return "unchanged"
    db.execute("""INSERT INTO posts VALUES (:id, :version, :title, :content)
        ON CONFLICT(id) DO UPDATE SET version=excluded.version,
        title=excluded.title, content=excluded.content""", post)
    db.execute("UPDATE corpus SET revision = revision + 1")
    return "queued"


def seed(path, filename):
    with open(filename, encoding="utf-8") as source, connection(path, write=True) as db:
        count = 0
        for line_number, line in enumerate(source, 1):
            try:
                count += ingest(db, json.loads(line)) == "queued"
            except ValueError as exc:
                raise ValueError(f"{filename}, line {line_number}: {exc}") from exc
        return count


def pending_snapshot(_tick, path):
    """Read each dirty corpus as a single Beam element for a small local blog."""
    with connection(path) as db:
        revision, indexed = db.execute("SELECT revision, indexed FROM corpus").fetchone()
        if revision == indexed:
            return
        posts = db.execute("SELECT id, title, content FROM posts ORDER BY id").fetchall()
    yield revision, posts


def publish(result, path):
    """Atomically replace all rankings only if this snapshot is still current."""
    revision, rows = result
    with connection(path, write=True) as db:
        updated = db.execute(
            "UPDATE corpus SET indexed=? WHERE revision=? AND indexed < ?",
            (revision, revision, revision),
        )
        if not updated.rowcount:
            return False
        db.execute("DELETE FROM keywords")
        db.executemany("INSERT INTO keywords VALUES (?, ?, ?)", rows)
    return True
