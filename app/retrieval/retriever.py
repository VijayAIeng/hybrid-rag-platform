from app.config import Settings
from app.models import Hit


class Retriever:
    def __init__(self, embedder, store, reranker, settings: Settings):
        self.embedder = embedder
        self.store = store
        self.reranker = reranker
        self.s = settings

    def retrieve(self, query: str, mode: str = "hybrid", rerank: bool = True,
                 top_k: int | None = None, filters: dict | None = None) -> list[Hit]:
        top_k = top_k or self.s.final_k
        dense, sparse = self.embedder.embed_query(query)

        # stage 1: cheap and wide
        candidates = self.store.search(dense, sparse, mode=mode,
                                       limit=self.s.candidate_k, filters=filters)

        # stage 2: expensive and narrow
        if rerank and self.reranker is not None:
            return self.reranker.rerank(query, candidates, top_k)
        return candidates[:top_k]
