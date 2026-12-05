from app.evaluation import metrics as m


def test_hit_and_mrr():
    ranked = ["a", "b", "c"]
    assert m.hit_at_k(ranked, {"c"}, 2) == 0.0
    assert m.hit_at_k(ranked, {"c"}, 3) == 1.0
    assert m.mrr(ranked, {"b"}) == 0.5


def test_duplicate_chunks_count_once():
    ranked = ["a", "a", "a", "b"]
    assert m.mrr(ranked, {"b"}) == 0.5
    assert m.recall_at_k(ranked, {"a", "b"}, 2) == 1.0


def test_ndcg_perfect_and_worst():
    assert m.ndcg_at_k(["a", "b"], {"a", "b"}, 2) == 1.0
    assert m.ndcg_at_k(["x", "y"], {"a"}, 2) == 0.0
