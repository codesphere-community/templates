"""Fetch only the fixed public tokenizer, configuration, license and safe weights."""
import hashlib
import tempfile
from pathlib import Path

import requests

from engine import DIRECTORY, MODEL

REVISION = "8123ea2e9354afb7ffcc6c8641d1b2f5ecf18301"
DIGESTS = {
    "config.json": "e6bf24d1cf58278dcb4ded7e885b71cb1c56299b34c8046b1b64395d17b1891f",
    "generation_config.json": "215d4506cf90f3590fe821bee47dc92e99caa06f2c1b36076693b5209980009c",
    "tokenizer.json": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "tokenizer_config.json": "283ec39d07ebfd1904aa2dee3c7d73524ed96c489fdb3915629900d3ab3ac319",
    "model.safetensors": "aff8914ec707fcaf9e2d4dc97197cded50b1c63e1d3a7a82e56f54d83ea47f80",
    "LICENSE": "832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e",
}


def verify(path, expected):
    if not path.is_file():
        return False
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest() == expected


def fetch(name, digest):
    path = DIRECTORY / name
    if verify(path, digest):
        print("Verified", name)
        return
    print("Downloading", name, flush=True)
    url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"
    with tempfile.TemporaryDirectory(dir=DIRECTORY) as folder:
        tmp = Path(folder) / name
        with requests.get(url, stream=True, timeout=(20, 120)) as response:
            response.raise_for_status()
            with tmp.open("wb") as out:
                for chunk in response.iter_content(1024 * 1024):
                    out.write(chunk)
        if not verify(tmp, digest):
            raise ValueError(f"{name} failed integrity verification. Retry setup.")
        tmp.replace(path)


if __name__ == "__main__":
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    for filename, expected in DIGESTS.items():
        fetch(filename, expected)
