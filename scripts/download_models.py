"""Fetch every model into ./models so the app can run fully offline.

    python -m scripts.download_models
"""
from app.config import get_settings
from app.generation.local_llm import ensure_model
from app.retrieval.embedder import Embedder
from app.retrieval.reranker import Reranker


def main() -> None:
    s = get_settings()
    print("LLM:", ensure_model(s))
    Embedder(s)
    print("embedding + BM25 models cached")
    Reranker(s)
    print("reranker cached")
    print(f"all models are in {s.models_dir}")


if __name__ == "__main__":
    main()
