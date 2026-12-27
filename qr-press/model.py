"""Prepare the exact model once. Serving never needs a Hugging Face token."""
from pathlib import Path

MODEL_ID = "stable-diffusion-v1-5/stable-diffusion-v1-5"
REVISION = "451f4fe16113bff5a5d2269ed5ad43b0592e9a14"
ROOT = Path(__file__).resolve().parent / "sd15"


def prepare():
    from huggingface_hub import snapshot_download

    snapshot_download(
        MODEL_ID, revision=REVISION, local_dir=ROOT, token=False,
        allow_patterns=["*.json", "*.txt", "*.fp16.safetensors"],
    )


def load():
    import torch
    from diffusers import StableDiffusionPipeline

    if not torch.cuda.is_available():
        raise RuntimeError("Select a CUDA workspace and check the PyTorch driver.")
    pipe = StableDiffusionPipeline.from_pretrained(
        str(ROOT), variant="fp16", use_safetensors=True, local_files_only=True,
        torch_dtype=torch.float16,
    ).to("cuda")
    if pipe.safety_checker is None:
        raise RuntimeError("Missing model safety checker")
    pipe.set_progress_bar_config(disable=True)

    def render(prompt, seed):
        with torch.inference_mode():
            result = pipe(
                prompt=prompt, generator=torch.Generator("cuda").manual_seed(seed),
                num_inference_steps=24, width=512, height=512, guidance_scale=7.5,
            )
        if result.nsfw_content_detected != [False]:
            return None
        return result.images[0]
    return render


if __name__ == "__main__":
    prepare()
