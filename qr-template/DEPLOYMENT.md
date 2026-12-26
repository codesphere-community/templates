# How to put a landscape inside a QR code on Codesphere

A trail map needs a working link more than it needs a mountain illustration. With Daymark you can use both. The trick is to let the image model choose colors while the QR encoder controls every square a scanner needs to read.

![Sample scannable Daymark print](qr-template.webp)

The sample encodes https://example.org. Try that link first, then compare it with your own.

## Try a print

Start with a short public URL. Choose Peaks and enter **peaks at dawn, sun on the right**. Create a print and download the PNG. Scan the code and compare the URL to the one you entered. Now try **mint night peaks right** to blend two palettes without changing the destination.

## A model small enough for a CPU

Daymark draws 32 training illustrations in memory at startup. Four scenes, four palettes and two sun positions provide the captions. A small neural network learns a mapping from those words to a field of RGB pixels. Your input stays on the server you choose, and no API key is needed.

The narrow vocabulary is deliberate. Asking for a lighthouse will have no effect. Choose a city, peaks, waves or dunes. Extra words are ignored.

## Deploy the template

1. Create a Codesphere workspace containing the Daymark template. Place the contents of the folder at the workspace root so the pipeline can find ci.yml.
2. Open the [CI pipeline](https://docs.codesphere.com/workspace-toolkit/deployment/configuring-ci-pipeline). Run Prepare. It selects Python 3.12 or installs it with Nix, installs the pinned packages in a virtual environment and runs the tests.
3. Check the test output. If the scanner test is skipped, install the native ZBar library on the test machine and rerun the tests for independent image verification.
4. Start the run stage. Uvicorn listens on port 3000. Open the preview, create a sample and download it. Keep access private until you have configured traffic limits.

## Why the code stays readable

The model contributes up to 42% of each color channel. Dark squares remain dark, light squares remain light, and the three large corner patterns stay black and white. The empty white border helps a scanner find the edges. Avoid cropping that border when you place the PNG on a poster.

In local tests, an independent decoder read 16 designs as original PNGs, small previews and recompressed JPEGs. Try a physical proof under the lighting where people will use it before ordering a print run.

*Prepared with OpenAI Codex assistance. The local model and API passed the checks described here. Deployment on a hosted Codesphere workspace remains unverified.*
