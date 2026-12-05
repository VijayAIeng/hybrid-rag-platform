
import json
import sys
import time
from statistics import mean

from app.config import get_settings
from app.evaluation import metrics as m
from app.services import build_services

K = 5
STRATEGIES = {
    "dense only": dict(mode="dense", rerank=False),
    "bm25 only": dict(mode="sparse", rerank=False),
    "hybrid (RRF)": dict(mode="hybrid", rerank=False),
    "hybrid + rerank": dict(mode="hybrid", rerank=True),
}


def main(path: str) -> None:
    svc = build_services(get_settings())
    rows = [json.loads(line) for line in open(path) if line.strip()]
    print(f"{len(rows)} questions, k={K}\n")

    lines = [f"| strategy | hit@{K} | recall@{K} | MRR | nDCG@{K} | avg latency (ms) |",
             "|---|---|---|---|---|---|"]

    for name, kw in STRATEGIES.items():
        hit, rec, rr, nd, lat = [], [], [], [], []
        for row in rows:
            relevant = set(row["relevant_sources"])
            t0 = time.perf_counter()
            hits = svc.retriever.retrieve(row["question"], top_k=K, **kw)
            lat.append((time.perf_counter() - t0) * 1000)
            ranked = [h.source for h in hits]
            hit.append(m.hit_at_k(ranked, relevant, K))
            rec.append(m.recall_at_k(ranked, relevant, K))
            rr.append(m.mrr(ranked, relevant))
            nd.append(m.ndcg_at_k(ranked, relevant, K))
        lines.append(f"| {name} | {mean(hit):.3f} | {mean(rec):.3f} | "
                     f"{mean(rr):.3f} | {mean(nd):.3f} | {mean(lat):.0f} |")

    table = "\n".join(lines)
    print(table)
    open("eval/results.md", "w").write(table + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
