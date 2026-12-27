import json
import math
import tempfile
import unittest
from pathlib import Path

import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions

from blog_keywords import pipeline, store
from blog_keywords.api import create_app


def post(key="first", content="quartz quartz shared", version=1):
    return dict(id=key, version=version, title="The", content=content)


class RankingTests(unittest.TestCase):
    def test_tf_and_smoothed_idf(self):
        features = pipeline.term_counts((2, [
            ("a", "The", "Quartz quartz shared"), ("b", "And", "shared amber"),
        ]))
        revision, rows = pipeline.rank_terms(features)
        self.assertEqual(revision, 2)
        self.assertEqual(rows[0][0:2], ("a", "quartz"))
        self.assertAlmostEqual(rows[0][2], 2 / 3 * (1 + math.log(3 / 2)))
        self.assertAlmostEqual(rows[1][2], 1 / 3)

    def test_stop_words_unicode_and_tie_breaks(self):
        features = pipeline.term_counts((1, [
            ("a", "the", "zinc amber"), ("b", "it", "and the to"),
        ]))
        self.assertEqual(pipeline.rank_terms(features, limit=1)[1][0][1], "amber")
        self.assertEqual(len(pipeline.rank_terms(features)[1]), 2)
        self.assertEqual(pipeline.tokenize("CAFÉ cafe\u0301"), {"café": 2})

    def test_live_source_is_unbounded(self):
        graph = beam.Pipeline(options=PipelineOptions([], streaming=True))
        self.assertFalse(pipeline.build(graph, "unused.db").is_bounded)


class StoreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = str(Path(directory.name) / "test.sqlite")
        store.initialize(self.path)
        token = "test-only-key-for-local-fixtures"
        self.client = create_app(self.path, token).test_client()
        self.auth = {"Authorization": f"Bearer {token}"}

    def send(self, item):
        return self.client.post("/posts", json=item, headers=self.auth)

    def get(self, key="first"):
        return self.client.get(f"/posts/{key}/keywords", headers=self.auth)

    def latest(self):
        return next(store.pending_snapshot(None, self.path))

    def test_auth_input_and_not_found(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.post("/posts", json=post()).status_code, 401)
        self.assertEqual(self.client.get("/posts/first/keywords").status_code, 401)
        self.assertEqual(self.get().status_code, 404)
        for item in ([], {}, post(version=True), post(version=0), post(content=" "), post("../bad")):
            self.assertEqual(self.send(item).status_code, 400)
        self.assertEqual(self.send(post(content="a" * 1_000_001)).status_code, 413)
        with self.assertRaises(ValueError):
            create_app(self.path, "")

    def test_atomic_seed_replay_and_persistence(self):
        fixture = Path(self.path).with_suffix(".jsonl")
        fixture.write_text(json.dumps(post()) + "\n{}\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "line 2"):
            store.seed(self.path, fixture)
        self.assertEqual(self.get().status_code, 404)
        self.assertEqual(store.seed(self.path, "sample.jsonl"), 3)
        self.assertEqual(store.seed(self.path, "sample.jsonl"), 0)
        store.initialize(self.path)
        self.assertEqual(self.get("sourdough").status_code, 202)
        pipeline.run(self.path, once=True)
        self.assertEqual(self.get("sourdough").json["keywords"][0]["word"], "sourdough")
        self.assertEqual(list(store.pending_snapshot(0, self.path)), [])

    def test_retries_edits_stale_events_and_beam_replays(self):
        self.assertEqual(self.send(post()).status_code, 202)
        old = pipeline.rank_terms(pipeline.term_counts(self.latest()))
        self.assertEqual(self.send(post()).json["status"], "unchanged")
        self.assertEqual(self.send(post(content="conflict")).status_code, 409)
        self.assertEqual(self.send(post(content="violet", version=2)).status_code, 202)
        self.assertEqual(self.send(post()).json["status"], "stale")
        self.assertFalse(store.publish(old, self.path))
        self.assertEqual(self.get().status_code, 202)
        snapshot = self.latest()
        self.assertEqual(len(snapshot[1]), 1)
        result = pipeline.rank_terms(pipeline.term_counts(snapshot))
        self.assertTrue(store.publish(result, self.path))
        self.assertFalse(store.publish(result, self.path))
        self.assertEqual(self.get().json["keywords"], [{"word": "violet", "score": 1.0}])

    def test_failed_commit_preserves_pending_revision(self):
        self.send(post())
        with self.assertRaisesRegex(Exception, "UNIQUE"):
            store.publish((1, [("first", "quartz", 1), ("first", "quartz", 1)]), self.path)
        self.assertEqual(self.get().status_code, 202)
        self.assertEqual(self.latest()[0], 1)

    def test_synthetic_two_hundred_post_import(self):
        fixture = Path(self.path).with_suffix(".jsonl")
        fixture.write_text("".join(json.dumps(post(f"post-{i}")) + "\n" for i in range(200)))
        self.assertEqual(store.seed(self.path, fixture), 200)
        pipeline.run(self.path, once=True)
        self.assertEqual(self.get("post-199").json["revision"], 200)
        self.assertAlmostEqual(self.get("post-0").json["keywords"][0]["score"], 2/3)
