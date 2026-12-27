# Can a print still scan after you add an illustration?

![Woodblock-inspired print with a sun and waves](static/sample.png)

This print points to [Codesphere](https://codesphere.com/). The small squares hold the link. The waves behind them came from a local Stable Diffusion model. Keeping the two jobs separate lets us retry the contrast without generating a second image or sending the destination to a model.

## Keep the link out of the prompt

Try a destination of `https://codesphere.com/` with seed `4381` and this prompt.

> Japanese woodblock print of an orange sun over blue ocean waves, indigo ink and ivory paper

The browser sends those fields in one JSON POST to the same server. Only the prompt and seed reach the [model loader](model.py). It reads a pinned snapshot of SD 1.5 using half-precision safetensors, runs 24 diffusion steps and keeps the safety checker enabled. If the checker withholds a result, the app returns no picture. The destination is never fetched. This is a formatting tool and does not verify who owns a link or whether it is safe.

At serving time the model can run offline. The server holds the request and generated PNG in memory, sets no-store on the response and does not write user images to disk. Check your proxy logs, browser history and workspace access policies separately. The saved image itself contains the full destination.

## Give the scanner a second vote

In [press.py](press.py), the QR encoder uses high error correction. We draw each module at 18 pixels and add a four-module white border. The three finder patterns and timing rows stay high contrast. Everywhere else the design starts with a 38% ink layer over the artwork.

ZXing-C++ decodes the composite and a copy reduced to a third of the width. Each must yield one QR with the requested bytes. A failure raises the ink level to 55%, then 72%, then a plain high-contrast code. An undecodable result fails closed. This retry only changes pixels and reuses the original render.

I tried eight renders across four prompts and encoded URLs of 20, 100 and 240 characters on each. All 24 passed both digital checks on a Colab L4. Six succeeded at 38% ink, seventeen needed 55%, and one needed 72%. These counts will vary with the model environment. Run [batch.py](batch.py) to repeat the experiment. Test a physical proof under typical light and at the intended viewing distance before committing to a print run.

## Bring the template to Codesphere

1. Create a private Linux GPU workspace using the [Codesphere getting started guide](https://docs.codesphere.com/getting-started). Use the contents of this template folder as the project root. If importing the whole collection, copy the contents of `qr-press/` including the dotfiles to a separate project first. The pipeline expects `ci.yml` at the root.
2. Select Python 3.12 with venv support, an NVIDIA device and drivers compatible with PyTorch CUDA 12.8. Reserve room for Python packages, caches and about 2.7 GB of model files. An 8 GB or larger GPU is a starting estimate. Confirm capacity in the actual workspace.
3. Review the [model license and intended uses](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5). Allow outbound access to PyPI, PyTorch and Hugging Face for preparation. No API token is required for this public snapshot.
4. Open CI and Deploy, sync the landscape with [ci.yml](ci.yml) and execute the prepare stage. It builds `.venv` and stores the local snapshot in `sd15/`. Keep both under the persistent project root. A restart should reuse those files.
5. Run the test stage. Five local tests exercise input validation, actual QR decoding, retries, busy responses and withheld results. The smoke step uses a real GPU, requests a print through Flask and reopens the PNG. Look for `PNG verified` and the device name.
6. Run the service and open port 3000 privately. Change the destination and create a print. The old download disappears until the new code passes. If a second request arrives during generation it receives HTTP 429. One process owns one model. Put authentication, HTTPS and rate limits in front before opening the service more widely.
7. Restart the service and repeat the print without downloading any weights. If startup fails, check the driver, available memory and presence of the four safetensors files. Re-run preparation to repair an incomplete snapshot.

## What was tested

The example PNG was generated on an RTX 4090 with PyTorch 2.8.0+cu128. A browser test against that machine also generated a different print and started a PNG download. The smoke test passed on that GPU and a Colab L4 with its preinstalled PyTorch 2.14.1+cu130. Both decoded the sample at 666 and 222 pixels. The hosted Codesphere pipeline and physical printing still need validation.

The template and walkthrough were developed with OpenAI Codex. The illustration uses the model linked above.
