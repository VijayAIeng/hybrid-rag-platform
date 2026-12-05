from app.config import Settings
from app.retrieval.retriever import Retriever
from tests.fakes import FakeEmbedder, FakeStore, OverlapReranker, make_hit


def _hits():
    return [
        make_hit(0, "company picnic is in june"),
        make_hit(1, "employees get twenty five days of paid leave"),
        make_hit(2, "parking rules for visitors"),
    ]


def test_reranker_reorders_first_stage_results():
    r = Retriever(FakeEmbedder(), FakeStore(_hits()), OverlapReranker(), Settings())
    top = r.retrieve("how many days of paid leave", top_k=1)
    assert top[0].id == "1"


def test_without_rerank_keeps_store_order():
    r = Retriever(FakeEmbedder(), FakeStore(_hits()), OverlapReranker(), Settings())
    top = r.retrieve("how many days of paid leave", rerank=False, top_k=2)
    assert [h.id for h in top] == ["0", "1"]


def test_candidate_pool_comes_from_settings():
    store = FakeStore(_hits())
    Retriever(FakeEmbedder(), store, None, Settings(candidate_k=77)).retrieve("x")
    assert store.last_limit == 77
