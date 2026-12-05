from dataclasses import dataclass, field


@dataclass
class Hit:
    id: str
    score: float
    text: str
    source: str
    doc_id: str
    page: int | None = None
    chunk_index: int = 0
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "page": self.page,
            "score": round(self.score, 4),
            "text": self.text,
        }
