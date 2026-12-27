"""Optional offline stress check using eight GPU renders and 24 QR codes."""
from collections import Counter
from io import BytesIO

from PIL import Image

from model import load
from press import print_qr, reads

PROMPTS = [
    "blue mountain landscape at sunrise, linocut",
    "golden koi pond in a botanical garden, watercolor",
    "paper collage of autumn leaves",
    "coral reef and sea turtles, flat illustration",
]
URLS = ["https://example.org/" + tail for tail in ("", "p" * 80, "q" * 220)]


def main():
    render = load()
    summary = Counter()
    for seed, prompt in enumerate(PROMPTS * 2):
        art = render(prompt, seed)
        if art is None:
            raise RuntimeError(f"Image withheld for seed {seed}")
        for url in URLS:
            png, ink = print_qr(url, art)
            image = Image.open(BytesIO(png))
            for size in (image.width, image.width // 3):
                if not reads(image.resize((size, size)), url):
                    raise RuntimeError(f"Mismatch for seed {seed} at {size}px")
            summary[ink] += 1
    print("GPU BATCH verified", sum(summary.values()), "ink", dict(summary))


if __name__ == "__main__":
    main()
