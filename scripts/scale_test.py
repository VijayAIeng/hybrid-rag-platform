
import argparse
import time

import numpy as np

from app.config import get_settings
from app.ingestion.chunker import split_text
from app.ingestion.pipeline import point_id
from app.services import build_services

PROBES = [
    "history of the roman empire", "how does photosynthesis work",
    "causes of the first world war", "structure of the human heart",
    "theory of general relativity", "industrial revolution in britain",
    "how do vaccines work", "plate tectonics and earthquakes",
]


def load(svc, target: int) -> None:
    from datasets import load_dataset

    ds = load_dataset("wikimedia/wikipedia", "20231101.en", split="train", streaming=True)
    s = svc.settings
    buffer, done, t0 = [], 0, time.time()

    for article in ds:
        doc_id = str(article["id"])
        for i, chunk in enumerate(split_text(article["text"], s.chunk_size, s.chunk_overlap)):
            buffer.append({
                "id": point_id(doc_id, i), "text": chunk, "doc_id": doc_id,
                "source": article["title"], "chunk_index": i, "page": None,
                "department": None,
            })
        if len(buffer) >= 512:
            svc.pipeline.index_records(buffer)
            done += len(buffer)
            buffer = []
            rate = done / (time.time() - t0)
            print(f"{done:>9,} chunks  {rate:6.0f} chunks/s", flush=True)
            if done >= target:
                break


def latency(svc, n: int) -> None:
    r = svc.retriever
    stages = {"hybrid": [], "hybrid+rerank": []}
    for i in range(n):
        q = PROBES[i % len(PROBES)]
        t = time.perf_counter(); r.retrieve(q, rerank=False)
        stages["hybrid"].append((time.perf_counter() - t) * 1000)
        t = time.perf_counter(); r.retrieve(q, rerank=True)
        stages["hybrid+rerank"].append((time.perf_counter() - t) * 1000)

    print(f"collection size: ~{svc.store.count():,} chunks")
    for name, v in stages.items():
        p50, p95, p99 = np.percentile(v, [50, 95, 99])
        print(f"{name:15s} p50={p50:6.0f}ms  p95={p95:6.0f}ms  p99={p99:6.0f}ms")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("load").add_argument("--chunks", type=int, default=100_000)
    sub.add_parser("latency").add_argument("--queries", type=int, default=100)
    args = ap.parse_args()

    svc = build_services(get_settings())
    load(svc, args.chunks) if args.cmd == "load" else latency(svc, args.queries)
