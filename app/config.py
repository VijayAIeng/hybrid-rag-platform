from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    qdrant_url: str = "http://localhost:6333"
    collection: str = "enterprise_docs"
    device: str = "cpu"
    models_dir: str = str(Path(__file__).resolve().parent.parent / "models")

    dense_model: str = "BAAI/bge-small-en-v1.5"
    dense_dim: int = 384
    sparse_model: str = "Qdrant/bm25"
    reranker_model: str = "BAAI/bge-reranker-base"

    # chunking is measured in words, not characters
    chunk_size: int = 180
    chunk_overlap: int = 30

    candidate_k: int = 50   # how many chunks the first stage pulls
    final_k: int = 5        # how many survive reranking
    hnsw_ef: int = 128

    # "local" runs Qwen inside this process; "openai" talks to any OpenAI-compatible server
    llm_backend: str = "local"
    llm_repo: str = "Qwen/Qwen3.5-4B"
    hf_token: str = ""
    max_new_tokens: int = 512

    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "llama3.1:8b"
    llm_api_key: str = "ollama"
    history_turns: int = 4
    max_upload_mb: int = 50
    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
