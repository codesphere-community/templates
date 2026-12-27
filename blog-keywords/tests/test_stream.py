"""Run a real unbounded Beam pipeline and submit events between its ticks."""
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import requests


class LiveStreamTests(unittest.TestCase):
    def test_new_posts_retries_and_edits_in_one_process(self):
        with tempfile.TemporaryDirectory() as directory:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            token = secrets.token_urlsafe(32)
            env = dict(os.environ, HOST="127.0.0.1", PORT=str(port), BLOG_TOKEN=token)
            db = str(Path(directory) / "stream.sqlite")
            process = subprocess.Popen(
                [sys.executable, "-m", "blog_keywords", "--db", db, "serve"], env=env,
            )
            try:
                with requests.Session() as client:
                    client.headers["Authorization"] = "Bearer " + token
                    client.trust_env = False
                    base = f"http://127.0.0.1:{port}"

                    def wait_for(path):
                        deadline = time.monotonic() + 30
                        while time.monotonic() < deadline:
                            self.assertIsNone(process.poll(), "stream process stopped")
                            try:
                                response = client.get(base + path, timeout=3)
                                if response.status_code == 200:
                                    return response.json()
                                self.assertEqual(response.status_code, 202)
                            except requests.ConnectionError:
                                if path != "/health":
                                    raise
                            time.sleep(0.15)
                        self.fail(f"timeout waiting for {path}")

                    def send(key, content, version=1):
                        event = dict(id=key, version=version, title="The", content=content)
                        response = client.post(base + "/posts", json=event, timeout=5)
                        response.raise_for_status()
                        return response.json()["status"]

                    wait_for("/health")
                    self.assertEqual(send("alpha", "quartz"), "queued")
                    self.assertEqual(wait_for("/posts/alpha/keywords")["keywords"][0]["score"], 1.0)
                    self.assertEqual(send("beta", "violet"), "queued")
                    updated = wait_for("/posts/alpha/keywords")
                    self.assertGreater(updated["keywords"][0]["score"], 1.0)
                    self.assertEqual(send("beta", "violet"), "unchanged")
                    self.assertEqual(send("beta", "quartz", 2), "queued")
                    edited = wait_for("/posts/beta/keywords")
                    self.assertEqual(edited["revision"], 3)
                    self.assertEqual(edited["keywords"], [{"word": "quartz", "score": 1.0}])
                    self.assertEqual(wait_for("/posts/alpha/keywords")["keywords"][0]["score"], 1.0)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
