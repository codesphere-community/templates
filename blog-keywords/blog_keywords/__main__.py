import argparse
import os
import threading
from pathlib import Path

from waitress import create_server

from . import store
from .api import create_app
from .pipeline import run


def main():
    parser = argparse.ArgumentParser(description="Index a small blog using Apache Beam")
    parser.add_argument("--db", type=Path, default=Path("data/blog.db"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed").add_argument("file")
    commands.add_parser("serve")
    commands.add_parser("once")
    args = parser.parse_args()
    path = str(args.db.resolve())
    store.initialize(path)
    if args.command == "seed":
        print(f"{store.seed(path, args.file)} posts queued")
    elif args.command == "once":
        run(path, once=True)
    else:
        app = create_app(path, os.environ.get("BLOG_TOKEN"))
        server = create_server(
            app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "3000")),
            max_request_body_size=1_000_000,
        )
        threading.Thread(target=server.run, daemon=True).start()
        try:
            run(path)
        finally:
            server.close()


if __name__ == "__main__":
    main()
