"""A compact caption-to-pixels network and deterministic QR compositor."""
import re
from itertools import product

import numpy as np
from PIL import Image, ImageDraw
from reportlab.graphics.barcode.qrencoder import QRCode, QR8bitByte, QRErrorCorrectLevel

# Synthetic posters supply the training targets, never the inference path.
PALETTES = {
    "dawn": ("#6159c2", "#ffa592", "#fff5bc", "#c55f93", "#572f84", "#181c54"),
    "mint": ("#008fa6", "#dafdb2", "#fffcd0", "#41bda3", "#0c817e", "#07354a"),
    "ember": ("#db4054", "#ffd169", "#fff5cb", "#e57935", "#a02b48", "#351337"),
    "night": ("#191350", "#5f7dee", "#d9faff", "#4851b5", "#242775", "#100b38"),
}
SCENES = ["peaks", "waves", "dunes", "city"]
SIDES = ["left", "right"]
GROUPS = [SCENES, list(PALETTES), SIDES]
SIZE = 128


def poster(scene, palette, side):
    top, bottom, sun, *layers = PALETTES[palette]
    sky = Image.linear_gradient("L").resize((SIZE, SIZE))
    img = Image.composite(Image.new("RGB", sky.size, bottom), Image.new("RGB", sky.size, top), sky)
    draw = ImageDraw.Draw(img)
    x = 42 if side == "left" else 86
    draw.ellipse((x-24, 15, x+24, 63), fill=sun)
    rng = np.random.default_rng(11)
    for layer, color in enumerate(layers):
        base = 55 + layer * 19
        if scene == "city":
            for i in range(-6, SIZE, 12):
                y = base + int(rng.integers(-22, 12))
                draw.rectangle((i, y, i+12, SIZE), fill=color)
                for k in range(y + 5, base + 18, 6):
                    if rng.random() < .6:
                        draw.rectangle((i+3, k, i+5, k+1), fill=sun)
        else:
            if scene == "peaks":
                a = [(i, base + int(rng.integers(-26, 20))) for i in range(0, SIZE+1, 16)]
            elif scene == "waves":
                a = [(i, base + 8*np.sin(i/8+layer*2)+4*np.cos(i/4)) for i in range(SIZE)]
            else:
                a = [(i, base + 14*np.sin(i/32+layer*2)) for i in range(SIZE)]
            draw.polygon([(0, SIZE), *a, (SIZE, SIZE)], fill=color)
    return img


def features(caption):
    tokens = set(re.findall("[a-z]+", caption.lower()))
    parts = []
    for group in GROUPS:
        weights = np.array([name in tokens for name in group], dtype=np.float32)
        if not weights.any():
            raise ValueError("Include one of " + ", ".join(group) + ".")
        parts.append(weights / weights.sum())
    return np.concatenate(parts)


class PosterNet:
    """Random-feature neural net. Fit the output layer by ridge regression."""
    def __init__(self):
        captions = list(product(*GROUPS))
        x = np.stack([features(" ".join(c)) for c in captions])
        y = np.stack([np.asarray(poster(*c)) for c in captions]).reshape(len(x), -1)
        rng = np.random.default_rng(17)
        self.hidden = rng.standard_normal((x.shape[1], 96)).astype(np.float32)
        self.bias = rng.standard_normal(96).astype(np.float32)
        h = self.encode(x)
        gram = h @ h.T + .05 * np.eye(len(h), dtype=np.float32)
        self.output = (h.T @ np.linalg.solve(gram, y.astype(np.float32))).astype(np.float32)

    def encode(self, x):
        return np.tanh(x @ self.hidden + self.bias)

    def paint(self, caption):
        rgb = self.encode(features(caption)) @ self.output
        pixels = np.clip(rgb.reshape(SIZE, SIZE, 3), 0, 255).astype(np.uint8)
        return Image.fromarray(pixels)


def compose(data, image):
    if not data.strip() or len(data) > 120 or not data.isascii() or not data.isprintable():
        raise ValueError("Enter 1–120 printable ASCII characters. Percent-encode international URLs.")
    qr = QRCode(None, QRErrorCorrectLevel.H)
    qr.addData(QR8bitByte(data))
    qr.make()
    modules = np.array(qr.modules, dtype=bool)
    n = len(modules)
    # Leave finder patterns, separators, and timing lines black and white.
    reserved = np.zeros_like(modules)
    reserved[:8, :8] = reserved[-8:, :8] = reserved[:8, -8:] = True
    reserved[6, :] = reserved[:, 6] = True
    scale = max(12, 960 // (n+8))
    def expand(mask):
        return mask.repeat(scale, axis=0).repeat(scale, axis=1)[:, :, None]
    ink = expand(modules)
    bg = np.asarray(image.resize((n*scale, n*scale), Image.Resampling.BICUBIC))
    shaded = np.where(ink, bg * .42, 255 - (255 - bg) * .42)
    pixels = np.where(expand(reserved), np.where(ink, 0, 255), shaded).astype(np.uint8)
    return Image.fromarray(np.pad(pixels, ((4*scale, 4*scale), (4*scale, 4*scale), (0, 0)),
                                  constant_values=255))
