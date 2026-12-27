import io
import unittest
from unittest.mock import patch

from PIL import Image

from app import create_app
from press import fields, print_qr, reads

URL = "https://codesphere.com/?from=demo&item=qr#start"
SAMPLE = dict(url=URL, prompt="Blue iris", seed=0)
ART = Image.effect_noise((512, 512), 100).convert("RGB")


class PressTest(unittest.TestCase):
    def setUp(self):
        self.client = create_app(lambda prompt, seed: ART).test_client()

    def test_real_decode(self):
        for url in (URL, "http://example.org", "https://example.org/" + "a" * 220):
            with self.subTest(url=url):
                raw, ink = print_qr(url, ART)
                img = Image.open(io.BytesIO(raw))
                self.assertTrue(reads(img, url))
                self.assertTrue(reads(img.resize((img.width // 3,) * 2), url))
                self.assertEqual(img.getpixel((71, 71)), (255, 255, 255))

    def test_retry_then_reject(self):
        with patch("press.reads", side_effect=[True, False, True, True]):
            self.assertEqual(print_qr(URL, ART)[1], 55)
        with patch("press.reads", return_value=False):
            self.assertEqual(self.client.post("/print", json=SAMPLE).status_code, 503)

    def test_bad_fields(self):
        for args in [dict(url=x) for x in ("file:///tmp", "https://", "https://a:b@site",
                                           "https://a:65536", "https://a b", "https://a/é")] + [
            dict(prompt="   "), dict(prompt="a\nb"), dict(seed=True), dict(seed=-1),
            dict(seed=1.5), dict(seed=2**31)
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                fields(SAMPLE | args)
        self.assertEqual(self.client.post("/print", data="no").status_code, 400)
        self.assertEqual(self.client.post("/print", json={"x": "a"*4096}).status_code, 413)

    def test_headers(self):
        response = self.client.post("/print", json=SAMPLE)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "image/png")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["X-Seed"], "0")

    def test_busy_and_safety(self):
        def blocked(prompt, seed):
            result = client.post("/print", json=SAMPLE)
            self.assertEqual(result.status_code, 429)
            return None

        client = create_app(blocked).test_client()
        for _ in range(2):
            self.assertEqual(client.post("/print", json=SAMPLE).status_code, 422)


if __name__ == "__main__":
    unittest.main()
