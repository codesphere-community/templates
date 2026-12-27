"""Local fill-in-the-middle inference. No remote code, chat endpoint or shell."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL = "Qwen/Qwen2.5-Coder-0.5B"
DIRECTORY = Path(os.environ.get("MODEL_DIR", ROOT / "model"))
WINDOW = 768
MARKERS = ("<|fim_prefix|>", "<|fim_suffix|>", "<|fim_middle|>")


def around_gap(left, right):
    """Prefer nearby code on both sides. Give spare capacity to the longer side."""
    before = min(len(left), max(WINDOW // 2, WINDOW - len(right)))
    return left[-before:] if before else [], right[:WINDOW - before]


class Engine:
    def __init__(self):
        os.environ["HF_HOME"] = str(ROOT / ".cache" / "hf")
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TOKENIZERS_PARALLELISM"] = "false"
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        torch.set_num_threads(min(os.cpu_count() or 1, 4))
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(
            DIRECTORY, local_files_only=True, trust_remote_code=False
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            DIRECTORY, local_files_only=True, use_safetensors=True,
            trust_remote_code=False, dtype=torch.float32,
        ).eval()
        self.markers = [self.tokenizer.convert_tokens_to_ids(token) for token in MARKERS]
        self.stops = list(self.tokenizer.get_added_vocab().values())

    def complete(self, prefix, suffix, limit):
        def encode(text):
            return self.tokenizer.encode(text, add_special_tokens=False)

        left, right = around_gap(encode(prefix), encode(suffix))
        start, end, middle = self.markers
        prompt = [start, *left, end, *right, middle]
        ids = self.torch.tensor([prompt])
        with self.torch.inference_mode():
            result = self.model.generate(
                input_ids=ids, attention_mask=self.torch.ones_like(ids),
                max_new_tokens=limit, do_sample=False, use_cache=True,
                eos_token_id=self.stops, pad_token_id=self.tokenizer.eos_token_id,
            )
        new = result[0, len(prompt):].tolist()
        if new and new[-1] in self.stops:
            new.pop()
        return self.tokenizer.decode(new, clean_up_tokenization_spaces=False)
