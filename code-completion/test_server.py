import unittest
from unittest.mock import Mock

from engine import around_gap, WINDOW
from server import create_app


class TestCompletion(unittest.TestCase):
    def setUp(self):
        self.model = Mock()
        self.model.complete.return_value = "  width * height\n"
        self.client = create_app(self.model).test_client()
        self.valid = {"prefix": "return ", "suffix": "\n"}

    def test_page_and_health(self):
        for route in ("/", "/static/style.css", "/static/app.js", "/health"):
            with self.client.get(route) as response:
                self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/model/config.json").status_code, 404)

    def test_code_and_whitespace_are_preserved(self):
        result = self.client.post("/complete", json=self.valid)
        self.assertEqual(result.json["text"], "  width * height\n")
        self.model.complete.assert_called_once_with("return ", "\n", 32)

    def test_bad_payloads_do_not_start_inference(self):
        for value in ([], {}, {"prefix": 3, "suffix": ""}, {"prefix": " ", "suffix": ""},
                      dict(self.valid, limit=False), dict(self.valid, limit=65)):
            self.assertEqual(self.client.post("/complete", json=value).status_code, 400)
        for length in (12001, 70000):
            response = self.client.post("/complete", json=dict(self.valid, prefix="x" * length))
            self.assertEqual(response.status_code, 413)
        self.model.complete.assert_not_called()

    def test_error_releases_lock_without_echoing_source(self):
        self.model.complete.side_effect = RuntimeError("hidden content")
        response = self.client.post("/complete", json=self.valid)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("hidden content", response.get_data(as_text=True))
        self.model.complete.side_effect = None
        self.assertEqual(self.client.post("/complete", json=self.valid).status_code, 200)

    def test_concurrent_request_fails_fast(self):
        def concurrent(*_):
            self.assertTrue(self.client.get("/health").json["busy"])
            self.assertEqual(self.client.post("/complete", json=self.valid).status_code, 429)
            return "ok"
        self.model.complete.side_effect = concurrent
        self.assertEqual(self.client.post("/complete", json=self.valid).json["text"], "ok")

    def test_budget_keeps_nearest_tokens(self):
        seq = list(range(1000))
        half = WINDOW // 2
        self.assertEqual(around_gap(seq, seq), (seq[-half:], seq[:half]))
        self.assertEqual(around_gap([], seq), ([], seq[:WINDOW]))
        self.assertEqual(around_gap(seq, [2]), (seq[1-WINDOW:], [2]))
