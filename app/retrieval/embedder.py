from pathlib import Path

import numpy as np

from app.config import Settings

# bge models expect this prefix on queries (not on documents)
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder:
    def __init__(self, settings: Settings):
        from fastembed import SparseTextEmbedding
        from sentence_transformers import SentenceTransformer

        self.dense = SentenceTransformer(settings.dense_model, device=settings.device)
        self.sparse = SparseTextEmbedding(
            settings.sparse_model, cache_dir=str(Path(settings.models_dir) / "fastembed"))

    def embed_docs(self, texts: list[str]):
        dense = self.dense.encode(texts, batch_size=32, normalize_embeddings=True,
                                  show_progress_bar=False)
        sparse = list(self.sparse.embed(texts))
        return np.asarray(dense), sparse

    def embed_query(self, query: str):
        dense = self.dense.encode(QUERY_PREFIX + query, normalize_embeddings=True)
        sparse = next(iter(self.sparse.query_embed(query)))
        return np.asarray(dense), sparse
