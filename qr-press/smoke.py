"""Offline model and web endpoint integration test."""
from io import BytesIO
from pathlib import Path
import sys

from PIL import Image

from app import create_app
from model import load
from press import reads


if __name__ == "__main__":
    import torch

    print(torch.__version__, torch.cuda.get_device_name())
    client = create_app(load()).test_client()
    payload = {
        "url": "https://codesphere.com/",
        "prompt": "Japanese woodblock print of an orange sun over blue ocean waves, indigo ink and ivory paper",
        "seed": 4381,
    }
    response = client.post("/print", json=payload)
    if response.status_code != 200:
        raise RuntimeError(response.get_json())
    image = Image.open(BytesIO(response.data))
    if not reads(image, payload["url"]) or not reads(image.resize((image.width // 3,)*2), payload["url"]):
        raise RuntimeError("PNG did not decode at both sizes")
    print("PNG verified", image.size, response.headers["X-Ink"], response.headers["X-Seed"])
    if "--sample" in sys.argv:
        Path("static").mkdir(exist_ok=True)
        Path("static/sample.png").write_bytes(response.data)
