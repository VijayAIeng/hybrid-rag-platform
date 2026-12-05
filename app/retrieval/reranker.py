from app.config import Settings
from app.models import Hit


class Reranker:
    """Cross-encoder: reads query and passage together, so it is slower but
    much more precise than comparing two independent embeddings."""

    def __init__(self, settings: Settings):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(settings.reranker_model, device=settings.device)

    def rerank(self, query: str, hits: list[Hit], top_k: int) -> list[Hit]:
        if not hits:
            return []
        scores = self.model.predict([(query, h.text) for h in hits], batch_size=16)
        for h, s in zip(hits, scores):
            h.score = float(s)
        return sorted(hits, key=lambda h: h.score, reverse=True)[:top_k]
