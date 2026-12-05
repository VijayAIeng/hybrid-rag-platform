import json

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.retrieval.retriever import Retriever
from app.services import Services
from tests.fakes import FakeEmbedder, FakeStore, OverlapReranker, make_hit


class FakeLLM:
    def __init__(self):
        self.condensed = False

    async def complete(self, messages, max_tokens=100):
        self.condensed = True
        return "paid leave days"

    async def stream(self, messages):
        for tok in ["You ", "get ", "25 days [1]."]:
            yield tok


class FakePipeline:
    def ingest_file(self, path, source, department):
        from app.ingestion.pipeline import IngestResult
        return IngestResult(doc_id="abc", source=source, chunks=3)


def make_client():
    settings = Settings()
    store = FakeStore([make_hit(0, "employees get 25 days of paid leave", "hr.pdf")])
    llm = FakeLLM()
    svc = Services(settings=settings, store=store,
                   retriever=Retriever(FakeEmbedder(), store, OverlapReranker(), settings),
                   pipeline=FakePipeline(), llm=llm)
    return TestClient(create_app(svc)), llm


def parse_sse(body: str):
    events = []
    for frame in body.strip().split("\n\n"):
        name = frame.split("\n")[0].removeprefix("event: ")
        data = json.loads(frame.split("\n")[1].removeprefix("data: "))
        events.append((name, data))
    return events


def test_chat_streams_sources_then_tokens():
    client, _ = make_client()
    with client:
        res = client.post("/api/chat", json={"message": "how many leave days?"})
    events = parse_sse(res.text)
    assert events[0][0] == "sources"
    assert events[0][1][0]["source"] == "hr.pdf"
    answer = "".join(d for n, d in events if n == "token")
    assert answer == "You get 25 days [1]."
    assert events[-1][0] == "done"


def test_followup_is_condensed_before_search():
    client, llm = make_client()
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    with client:
        client.post("/api/chat", json={"message": "and how many?", "history": history})
    assert llm.condensed


def test_empty_message_rejected():
    client, _ = make_client()
    with client:
        assert client.post("/api/chat", json={"message": ""}).status_code == 422


def test_ingest_rejects_unknown_extension():
    client, _ = make_client()
    with client:
        res = client.post("/api/ingest", files={"file": ("x.exe", b"nope")})
    assert res.status_code == 400


def test_ingest_ok():
    client, _ = make_client()
    with client:
        res = client.post("/api/ingest", files={"file": ("notes.txt", b"hello world")})
    assert res.status_code == 200
    assert res.json()["chunks"] == 3
