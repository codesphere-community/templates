# Splice

Splice suggests an insertion at the cursor or a replacement for selected text. The editor and a [Qwen2.5-Coder 0.5B base model](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B) run together in one CPU workspace. You review each suggestion, then insert, discard or undo it. The application never executes generated code.

![Splice showing a suggested expression in an area function](code-completion.webp)

Read [How a code model fills the gap between two lines](GUIDE.md) for the model prompt, the editor behavior and a reproducible example.

## Start locally

Use Python 3.11 or 3.12 with venv, Bash, an internet connection for setup, at least 4 GiB of available RAM and 5 GiB of free disk as a starting point. The public model needs no access token. The first setup fetches about 1 GB of weights plus Python packages.

```sh
bash setup.sh
.venv/bin/python -m unittest -v
.venv/bin/python smoke.py
.venv/bin/python server.py
```

Open [the editor](http://127.0.0.1:3000). Select **Suggest code** on the rectangle example, then **Insert code**. Use **Undo insert** before editing again to restore the previous selection. Ctrl or Command + Enter suggests or accepts, and Escape dismisses the pending suggestion. Copy code before leaving the page. Drafts stay in the current tab's memory.

## Run on Codesphere

1. Use the contents of this directory as the workspace root. In a monorepo checkout, first copy this folder into its own project so `ci.yml` sits directly under `/home/user/app`.
2. Choose a Python 3.11 or 3.12 runtime with pip and venv in both Prepare and Run. Pick the smallest CPU plan with sufficient memory and disk for both stages. The gallery's `boost` entry is a sizing estimate. Check available capacity in your installation.
3. Run **Prepare** in the [CI pipeline](https://docs.codesphere.com/workspace-toolkit/deployment/configuring-ci-pipeline). It installs the CPU build of PyTorch on Linux, verifies every downloaded file and runs unit tests plus a real completion. A failed checksum or unexpected model answer stops the build.
4. Start **Run**. Wait for `GET /health` to return the model name. The service listens on `0.0.0.0:3000` in the pipeline. Route the workspace root to that service. Open the preview and try all three examples.

The virtual environment, caches and model are under the project directory. Rerunning Prepare verifies and reuses the model. The default install uses the public Apache-2.0 model at [revision 8123ea2](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B/tree/8123ea2e9354afb7ffcc6c8641d1b2f5ecf18301). Its license is copied to `model/LICENSE`. Keep these files out of Git. For an existing verified install, set `MODEL_DIR` to the same directory for every command.

## Limits and troubleshooting

- Use this single-user demo behind private workspace access. There is no application login or per-user quota. The server serializes inference and returns 429 if occupied. Dismissing an in-flight request stops the UI waiting, but a running CPU call can still finish.
- The code on both sides of the selection is sent to the workspace. The app uses local model files and has no external inference provider, telemetry or database. Keep confidential data out of the editor and review your hosting provider's logging policies.
- The editor accepts 12,000 characters. The server limits JSON to 64 KiB and keeps the closest 768 context tokens. Output is capped at 64 new tokens. Use a short example and 16 tokens on slower machines.
- For a startup error, check the Python version and available RAM, then run `.venv/bin/python prepare.py` and `.venv/bin/python smoke.py`. A second server process loads a second model.
- Optional UI tests use Node 22. Run `npm install --no-save --package-lock=false --ignore-scripts jsdom@26.1.0`, then `node --test test_ui.cjs`.

## Verification scope

The model and the HTTP service were exercised locally on Apple Silicon with Python 3.12. Six Python tests and four jsdom tests cover the interface and API. The tests simulate UI interactions without browser layout. Deployment on Codesphere and visual checks in a browser remain unverified.
