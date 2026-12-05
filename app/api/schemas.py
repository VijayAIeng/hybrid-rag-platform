from pydantic import BaseModel, Field


class Turn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[Turn] = []
    department: str | None = None


class IngestResponse(BaseModel):
    doc_id: str
    source: str
    chunks: int
