import math


def dedupe(sources: list[str]) -> list[str]:
    """Several chunks can come from one document. Count each document once,
    at the rank where it first appears."""
    seen, out = set(), []
    for s in sources:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def hit_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return float(any(s in relevant for s in dedupe(ranked)[:k]))


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    found = {s for s in dedupe(ranked)[:k] if s in relevant}
    return len(found) / len(relevant) if relevant else 0.0


def mrr(ranked: list[str], relevant: set[str]) -> float:
    for i, s in enumerate(dedupe(ranked), 1):
        if s in relevant:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    docs = dedupe(ranked)[:k]
    dcg = sum(1.0 / math.log2(i + 2) for i, s in enumerate(docs) if s in relevant)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal if ideal else 0.0
