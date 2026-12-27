"""Place a locally rendered image behind contrast-controlled QR modules."""
from io import BytesIO
import unicodedata
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageOps
import qrcode
import zxingcpp

BORDER = 4
SCALE = 18


def fields(data):
    if not isinstance(data, dict):
        raise ValueError("Send a URL, prompt and optional seed.")
    url, prompt, seed = (data.get(k) for k in ("url", "prompt", "seed"))
    if not isinstance(url, str) or not 1 <= len(url) <= 240 or not url.isascii():
        raise ValueError("Use a URL of at most 240 ASCII characters. Encode Unicode first.")
    try:
        parts = urlsplit(url)
        valid = (parts.scheme in ("http", "https") and parts.hostname
                 and parts.username is None and parts.port != 0
                 and not any(c.isspace() or not c.isprintable() or c == chr(92) for c in url))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Enter an HTTP(S) URL without spaces or credentials.")
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 180 or any(
            unicodedata.category(c) == "Cc" for c in prompt):
        raise ValueError("Enter a single-line image prompt of 1 to 180 characters.")
    if seed is not None and (type(seed) is not int or not 0 <= seed < 2**31):
        raise ValueError("Seed must be a whole number from 0 to 2147483647.")
    return url, prompt.strip(), seed


def reads(image, url):
    results = zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode)
    return len(results) == 1 and results[0].bytes == url.encode("ascii")


def print_qr(url, art):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H, border=0)
    qr.add_data(url)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    n = len(matrix)
    side = n * SCALE
    image = ImageOps.fit(art.convert("RGB"), (side, side), method=Image.Resampling.LANCZOS)
    mono = qr.make_image(fill_color="black", back_color="white").convert("L")
    mono = mono.resize(image.size, Image.Resampling.NEAREST)
    mask = Image.new("L", (side, side))
    draw = ImageDraw.Draw(mask)
    for y in range(n):
        for x in range(n):
            finder = (x < 8 and (y < 8 or y >= n-8)) or (y < 8 and x >= n-8)
            if finder or x == 6 or y == 6:
                draw.rectangle((x*SCALE, y*SCALE, (x+1)*SCALE-1, (y+1)*SCALE-1), fill=255)
    ink = ImageOps.colorize(mono, "#12102b", "#fffdf6")
    for opacity in (0.38, 0.55, 0.72, 1.0):
        layer = Image.blend(image, ink, opacity)
        layer.paste(ink, mask=mask)
        final = ImageOps.expand(layer, BORDER*SCALE, fill="white")
        small = final.resize((final.width // 3,) * 2, Image.Resampling.LANCZOS)
        if reads(final, url) and reads(small, url):
            out = BytesIO()
            final.save(out, format="PNG")
            return out.getvalue(), round(opacity*100)
    raise RuntimeError("No verified QR available")
