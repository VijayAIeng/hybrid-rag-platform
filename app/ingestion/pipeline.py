import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.ingestion.chunker import split_text
from app.ingestion.loaders import load_file

BATCH = 64


@dataclass
class IngestResult:
    doc_id: str
    source: str
    chunks: int


def point_id(doc_id: str, chunk_index: int) -> str:
    # deterministic, so ingesting the same file twice overwrites instead of duplicating
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc_id}:{chunk_index}"))


class IngestionPipeline:
    def __init__(self, embedder, store, settings: Settings):
        self.embedder = embedder
        self.store = store
        self.s = settings

    def ingest_file(self, path: Path, source: str | None = None,
                    department: str | None = None) -> IngestResult:
        source = source or path.name
        doc_id = hashlib.sha256(path.read_bytes()).hexdigest()[:16]

        records = []
        idx = 0
        for text, meta in load_file(path):
            for chunk in split_text(text, self.s.chunk_size, self.s.chunk_overlap):
                records.append({
                    "id": point_id(doc_id, idx),
                    "text": chunk,
                    "doc_id": doc_id,
                    "source": source,
                    "chunk_index": idx,
                    "page": meta.get("page"),
                    "department": department,
                })
                idx += 1

        self.index_records(records)
        return IngestResult(doc_id=doc_id, source=source, chunks=len(records))

    def index_records(self, records: list[dict]) -> None:
        """Embed and upsert in batches. Used by file upload and the bulk loader."""
        for i in range(0, len(records), BATCH):
            batch = records[i : i + BATCH]
            dense, sparse = self.embedder.embed_docs([r["text"] for r in batch])
            self.store.upsert(batch, dense, sparse)
