# Daymark · a self-hosted QR studio

Daymark makes a downloadable QR code with an illustrated background. Enter a short link, choose a scene, and try **mint dunes, sun on the left**. Scan the result on your phone before printing.

![Daymark sample from the local model](qr-template.webp)

## Run locally

Use Python 3.12 on a CPU. The initial package installation requires Internet access. Once installed, the application trains and serves the small model on this machine. It needs no API key or model download.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export OPENBLAS_NUM_THREADS=1
python -m unittest -v
python -m uvicorn main:app --host 127.0.0.1 --port 3000
```

Open <http://127.0.0.1:3000>. To render a PNG without the interface, run this in another terminal.

```sh
curl --fail -o print.png http://127.0.0.1:3000/render \
  -H 'Content-Type: application/json' \
  -d '{"data":"https://example.org","caption":"waves at dawn right"}'
```

## What the image model understands

Include at least one word from each row. Uppercase letters and punctuation are fine.

| Setting | Accepted words |
| --- | --- |
| Scene | peaks, dunes, city, waves |
| Palette | dawn, mint, ember, night |
| Sun position | left, right |

Unknown words have no effect. Combining words within a group blends their input weights. Blends are experimental and can produce faint or doubled shapes. The QR payload is independent of the prompt and limited to 120 printable ASCII characters. Use percent encoding for international URLs.

At startup, the app draws 32 original synthetic poster targets. It trains a neural network with ten caption features, a fixed 96-unit random tanh layer and 49,152 color outputs. Ridge regression fits the readout layer. Inference maps the prompt directly to a 128 × 128 RGB image. This is a small closed-vocabulary illustration model. It cannot produce arbitrary scenes or photographs.

Daymark uses high error correction, four quiet modules on each edge, and solid black and white finder and timing patterns. Other modules preserve 42% of the generated color. The darkest possible light module stays above the brightest possible dark module in every color channel.

## Test the final image

Install the native ZBar library before running the tests to include the independent decode checks. On Debian the package is typically libzbar0. Without the library the test runner explicitly skips that test. All other tests are independent of ZBar.

The local tests decoded 16 scene/palette combinations in three forms each, including a reduced 270-pixel image and a JPEG recompression. Two additional checks decoded the WebP cover and a blended-palette poster, for 50 digital scans in total. Print stock, camera focus and lighting can still affect scanning.

## Codesphere deployment

Use this folder as the workspace root. The [pipeline](ci.yml) uses the single-workspace layout of the repository’s FastAPI template. Prepare selects Python 3.12, installs dependencies, and runs the tests. Run starts one worker. Expose port 3000 to the intended audience. The micro workspace in the metadata is a suggested starting point. Confirm available memory and Python before deployment.

For a shared instance, limit request size and request rate at the reverse proxy and restrict access to trusted users. Your browser sends the payload and prompt to this server. The application keeps no database and makes no external inference calls. Hosting and access logs depend on your deployment.

## Verification and disclosure

OpenAI Codex assisted with implementation, the synthetic training data, tests and write-up. The model, QR output and API were tested locally on Python 3.12. The JavaScript form handlers also passed a Node smoke test with simulated controls and a local API. Visual browser testing, a clean installation, physical printing and the Codesphere deployment remain unverified. See [How to put a landscape inside a QR code on Codesphere](DEPLOYMENT.md) for the deployment walkthrough.
