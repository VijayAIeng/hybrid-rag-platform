import numpy as np

from app.models import Hit


class FakeSparse:
    indices = np.array([1])
    values = np.array([1.0])


class FakeEmbedder:
    def embed_query(self, q):
        return np.zeros(4), FakeSparse()


class FakeStore:
    def __init__(self, hits):
        self.hits = hits
        self.last_limit = None

    def search(self, dense, sparse, mode="hybrid", limit=50, filters=None):
        self.last_limit = limit
        return list(self.hits)

    def count(self):
        return len(self.hits)


class OverlapReranker:
    """Scores by how many query words appear in the passage."""

    def rerank(self, query, hits, top_k):
        words = set(query.lower().split())
        for h in hits:
            h.score = float(len(words & set(h.text.lower().split())))
        return sorted(hits, key=lambda h: h.score, reverse=True)[:top_k]


def make_hit(i, text, source="doc.txt"):
    return Hit(id=str(i), score=1.0 / (i + 1), text=text, source=source,
               doc_id="d", chunk_index=i)
