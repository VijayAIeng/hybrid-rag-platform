import asyncio
import threading
from pathlib import Path
from typing import AsyncIterator

from app.config import Settings
from app.generation.text_utils import ThinkFilter, strip_think, to_multimodal

# Qwen's recommended sampling for non-thinking mode
SAMPLING = dict(do_sample=True, temperature=0.7, top_p=0.8, top_k=20)


def ensure_model(s: Settings) -> str:
    """Download the model into ./models on first run. Later runs find the
    .complete marker and never touch the network."""
    from huggingface_hub import snapshot_download

    target = Path(s.models_dir) / s.llm_repo.split("/")[-1].lower()
    marker = target / ".complete"
    if not marker.exists():
        print(f"Downloading {s.llm_repo} to {target} (one time, ~10 GB)...")
        snapshot_download(repo_id=s.llm_repo, local_dir=str(target),
                          token=s.hf_token or None)  # resumes if interrupted
        marker.touch()
    return str(target)


def _model_class():
    """The class name for Qwen3.5 differs between transformers versions, so try
    the ones that exist, newest name first."""
    import transformers

    for name in ("AutoModelForMultimodalLM", "AutoModelForImageTextToText",
                 "Qwen3_5ForConditionalGeneration"):
        cls = getattr(transformers, name, None)
        if cls is not None:
            return cls
    raise ImportError(
        "This transformers version cannot load Qwen3.5. "
        'Run: pip install -U "transformers>=5.3"')


class LocalLLM:
    """Qwen3.5 running inside the API process with Hugging Face transformers."""

    def __init__(self, settings: Settings):
        import torch
        from transformers import AutoProcessor

        self.name = settings.llm_repo
        self.max_new_tokens = settings.max_new_tokens
        path = ensure_model(settings)

        model_cls = _model_class()
        self.processor = AutoProcessor.from_pretrained(path)
        kwargs = {"device_map": "auto"} if torch.cuda.is_available() else {}
        try:
            self.model = model_cls.from_pretrained(path, dtype="auto", **kwargs)
        except TypeError:  # older transformers called it torch_dtype
            self.model = model_cls.from_pretrained(path, torch_dtype="auto", **kwargs)
        if not torch.cuda.is_available() and torch.backends.mps.is_available():
            self.model.to("mps")  # Apple Silicon GPU
        self.model.eval()

        self._gpu_lock = threading.Lock()  # one generation at a time
        self._generate_sync([{"role": "user", "content": "hi"}], max_new_tokens=1)  # warm-up
        print(f"LLM ready on {self.model.device}")

    def _encode(self, messages: list[dict]):
        inputs = self.processor.apply_chat_template(
            to_multimodal(messages), add_generation_prompt=True, tokenize=True,
            return_dict=True, return_tensors="pt",
            enable_thinking=False,  # Qwen3.5 thinks by default; RAG answers don't need it
        )
        return inputs.to(self.model.device)

    def _generate_sync(self, messages, max_new_tokens, greedy=True) -> str:
        inputs = self._encode(messages)
        opts = dict(do_sample=False) if greedy else SAMPLING
        with self._gpu_lock:
            out = self.model.generate(**inputs, max_new_tokens=max_new_tokens, **opts)
        new_tokens = out[0][inputs["input_ids"].shape[-1]:]
        return strip_think(self.processor.decode(new_tokens, skip_special_tokens=True))

    async def complete(self, messages: list[dict], max_tokens: int = 100) -> str:
        return await asyncio.to_thread(self._generate_sync, messages, max_tokens)

    async def stream(self, messages: list[dict]) -> AsyncIterator[str]:
        from transformers import TextIteratorStreamer

        inputs = self._encode(messages)
        streamer = TextIteratorStreamer(self.processor.tokenizer, skip_prompt=True,
                                        skip_special_tokens=True)

        def run():
            try:
                with self._gpu_lock:
                    self.model.generate(**inputs, streamer=streamer,
                                        max_new_tokens=self.max_new_tokens, **SAMPLING)
            except Exception:
                streamer.text_queue.put(streamer.stop_signal)  # don't leave the reader hanging
                raise

        worker = threading.Thread(target=run, daemon=True)
        worker.start()

        flt, it, end = ThinkFilter(), iter(streamer), object()
        while True:
            piece = await asyncio.to_thread(next, it, end)
            if piece is end:
                break
            text = flt.feed(piece)
            if text:
                yield text
        tail = flt.flush()
        if tail:
            yield tail
        worker.join()