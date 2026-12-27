# QR Press

Create a link QR with a locally generated illustration. A web form accepts the destination, prompt and optional seed. An independent decoder checks both the exported PNG and a smaller copy before the download link appears.

[How to deploy QR Press on Codesphere and reproduce the checks](GUIDE.md)

![An illustrated QR code for https://codesphere.com/](static/sample.png)

## Quick start

Use Python 3.12 on a private Linux GPU machine with a CUDA 12.8 compatible driver and a virtual environment module. Review the [model card and license](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5) before downloading the weights. From this directory, run the same steps as the CI recipe.

```sh
bash setup.sh
.venv/bin/python -m unittest -v
HF_HUB_OFFLINE=1 .venv/bin/python smoke.py
HF_HUB_OFFLINE=1 .venv/bin/python app.py
```

Open port 3000 on the private workspace. The app itself provides no login or per-user rate limit. Restrict access at the workspace or reverse proxy. Download buttons return images containing the link. Never encode secrets. Check the finished design on a phone before printing.

For tests without the model, install the first six packages in requirements.txt and run `python -m unittest -v`. To repeat the longer GPU test, use `HF_HUB_OFFLINE=1 .venv/bin/python batch.py`. No model weights are included in the repository.
