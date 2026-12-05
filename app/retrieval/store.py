from qdrant_client import QdrantClient
from qdrant_client import models as qm

from app.config import Settings
from app.models import Hit


class VectorStore:
    def __init__(self, settings: Settings):
        self.s = settings
        self.name = settings.collection
        self.client = QdrantClient(url=settings.qdrant_url, timeout=60)
        self._params = qm.SearchParams(
            hnsw_ef=settings.hnsw_ef,
            quantization=qm.QuantizationSearchParams(rescore=True, oversampling=2.0),
        )

    def ensure_collection(self) -> None:
        existing = {c.name for c in self.client.get_collections().collections}
        if self.name in existing:
            return

        self.client.create_collection(
            collection_name=self.name,
            vectors_config={
                "dense": qm.VectorParams(
                    size=self.s.dense_dim,
                    distance=qm.Distance.COSINE,
                    on_disk=True,  # full-precision vectors stay on disk, only used for rescoring
                    hnsw_config=qm.HnswConfigDiff(m=16, ef_construct=128),
                )
            },
            sparse_vectors_config={
                "sparse": qm.SparseVectorParams(modifier=qm.Modifier.IDF)
            },
            # int8 quantization keeps the search index ~4x smaller in RAM
            quantization_config=qm.ScalarQuantization(
                scalar=qm.ScalarQuantizationConfig(
                    type=qm.ScalarType.INT8, quantile=0.99, always_ram=True
                )
            ),
        )
        for field in ("doc_id", "source", "department"):
            self.client.create_payload_index(
                self.name, field_name=field, field_schema=qm.PayloadSchemaType.KEYWORD
            )

    def upsert(self, records: list[dict], dense, sparse) -> None:
        points = []
        for rec, d, sp in zip(records, dense, sparse):
            payload = {k: v for k, v in rec.items() if k != "id"}
            points.append(qm.PointStruct(
                id=rec["id"],
                vector={
                    "dense": d.tolist(),
                    "sparse": qm.SparseVector(indices=sp.indices.tolist(),
                                              values=sp.values.tolist()),
                },
                payload=payload,
            ))
        self.client.upsert(self.name, points=points, wait=True)

    def search(self, dense, sparse, mode: str = "hybrid", limit: int = 50,
               filters: dict | None = None) -> list[Hit]:
        flt = self._build_filter(filters)
        dense_vec = dense.tolist()
        sparse_vec = qm.SparseVector(indices=sparse.indices.tolist(),
                                     values=sparse.values.tolist())

        if mode == "dense":
            res = self.client.query_points(
                self.name, query=dense_vec, using="dense", limit=limit,
                query_filter=flt, search_params=self._params, with_payload=True)
        elif mode == "sparse":
            res = self.client.query_points(
                self.name, query=sparse_vec, using="sparse", limit=limit,
                query_filter=flt, with_payload=True)
        else:
            res = self.client.query_points(
                self.name,
                prefetch=[
                    qm.Prefetch(query=dense_vec, using="dense", limit=limit,
                                filter=flt, params=self._params),
                    qm.Prefetch(query=sparse_vec, using="sparse", limit=limit,
                                filter=flt),
                ],
                query=qm.FusionQuery(fusion=qm.Fusion.RRF),
                limit=limit, with_payload=True)

        return [self._to_hit(p) for p in res.points]

    def delete_doc(self, doc_id: str) -> None:
        self.client.delete(
            self.name,
            points_selector=qm.FilterSelector(filter=self._build_filter({"doc_id": doc_id})),
        )

    def list_sources(self, limit: int = 200) -> list[dict]:
        res = self.client.facet(self.name, key="source", limit=limit)
        return [{"source": h.value, "chunks": h.count} for h in res.hits]

    def delete_source(self, source: str) -> None:
        self.client.delete(
            self.name,
            points_selector=qm.FilterSelector(filter=self._build_filter({"source": source})),
        )

    def count(self) -> int:
        return self.client.count(self.name, exact=False).count

    @staticmethod
    def _build_filter(filters: dict | None):
        if not filters:
            return None
        must = [qm.FieldCondition(key=k, match=qm.MatchValue(value=v))
                for k, v in filters.items() if v is not None]
        return qm.Filter(must=must) if must else None

    @staticmethod
    def _to_hit(p) -> Hit:
        pl = p.payload or {}
        return Hit(
            id=str(p.id), score=p.score, text=pl.get("text", ""),
            source=pl.get("source", ""), doc_id=pl.get("doc_id", ""),
            page=pl.get("page"), chunk_index=pl.get("chunk_index", 0),
            meta={"department": pl.get("department")},
        )
