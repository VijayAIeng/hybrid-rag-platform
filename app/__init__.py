import os
from pathlib import Path

# Every model (LLM, embedder, reranker) is cached inside ./models so the whole
# project can be copied to another machine and run offline.
_default = Path(__file__).resolve().parent.parent / "models"
os.environ.setdefault("HF_HOME", str(Path(os.environ.get("MODELS_DIR", _default)) / "hf"))
