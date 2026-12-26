import ctypes as c
from ctypes.util import find_library
from io import BytesIO
import unittest

from PIL import Image
from fastapi.testclient import TestClient

from atelier import GROUPS
from main import app, model


def decode(image):
    """Read the final pixels via ZBar, entirely independent of the encoder."""
    z = c.CDLL(find_library("zbar"))
    ptr = c.c_void_p
    def api(name, result, *args):
        fn = getattr(z, "zbar_" + name)
        fn.argtypes, fn.restype = args, result
        return fn
    scanner = api("image_scanner_create", ptr)()
    handle = api("image_create", ptr)()
    data = image.convert("L").tobytes()
    try:
        api("image_set_format", None, ptr, c.c_ulong)(handle, int.from_bytes(b"Y800", "little"))
        api("image_set_size", None, ptr, c.c_uint, c.c_uint)(handle, *image.size)
        api("image_set_data", None, ptr, c.c_char_p, c.c_ulong, ptr)(handle, data, len(data), None)
        if api("scan_image", c.c_int, ptr, ptr)(scanner, handle) != 1:
            raise AssertionError("Expected one decoded symbol")
        symbol = api("image_first_symbol", ptr, ptr)(handle)
        return api("symbol_get_data", c.c_char_p, ptr)(symbol).decode("ascii")
    finally:
        api("image_destroy", None, ptr)(handle)
        api("image_scanner_destroy", None, ptr)(scanner)


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_form(self):
        self.assertIn("QR", self.client.get("/").text)

    def test_mixed_caption(self):
        a = model.paint("mint dawn city right").tobytes()
        b = model.paint("city mint right").tobytes()
        self.assertNotEqual(a, b)
        self.assertEqual(a, model.paint("a city at dawn in mint right").tobytes())

    def test_validation(self):
        for s in ["", " ", "\n", "x" * 121, "👋"]:
            reply = self.client.post("/render", json={"data": s, "caption": "mint city left"})
            self.assertEqual(reply.status_code, 422)
        reply = self.client.post("/render", json={"data": "x", "caption": "trees"})
        self.assertEqual(reply.status_code, 422)

    def test_output(self):
        for i, text in enumerate(["A", "https://example.org/?query=tea&size=2", "Q"*120]):
            img = self.render(text, f"{GROUPS[0][i]} dawn left")
            self.assertEqual(img.width, img.height)
            self.assertEqual(img.getpixel((0, 0)), (255, 255, 255))

    def render(self, text, caption):
        reply = self.client.post("/render", json={"data": text, "caption": caption})
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers["cache-control"], "no-store")
        return Image.open(BytesIO(reply.content))

    @unittest.skipUnless(find_library("zbar"), "Install libzbar0 for independent pixel validation")
    def test_independent_decode(self):
        for i in range(16):
            data = ["A", "https://example.org/cart?id=4&view=wide",
                    "Hello from the dunes!", "X"*120][i % 4]
            scene = GROUPS[0][i % 4]
            palette = GROUPS[1][i // 4]
            with self.subTest(scene=scene, palette=palette):
                img = self.render(data, f"{scene} {palette} {GROUPS[2][i % 2]}")
                self.assertEqual(decode(img), data)
                self.assertEqual(decode(img.resize((270, 270))), data)
                small = BytesIO()
                img.resize((360, 360)).save(small, "JPEG", quality=78)
                self.assertEqual(decode(Image.open(small)), data)

    @unittest.skipUnless(find_library("zbar"), "Install libzbar0 for independent pixel validation")
    def test_cover_and_blended_prompt(self):
        with Image.open("qr-template.webp") as cover:
            self.assertEqual(decode(cover), "https://example.org")
        payload = "https://example.org/?color=mint&side=left#sample"
        self.assertEqual(decode(self.render(payload, "dawn mint dunes left")), payload)
