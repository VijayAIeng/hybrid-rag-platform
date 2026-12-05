
import sys
from pathlib import Path

from tqdm import tqdm

from app.config import get_settings
from app.ingestion.loaders import SUPPORTED
from app.services import build_services


def main(folder: str) -> None:
    svc = build_services(get_settings())
    files = [p for p in Path(folder).rglob("*") if p.suffix.lower() in SUPPORTED]
    total = 0
    for path in tqdm(files, desc="ingesting"):
        try:
            total += svc.pipeline.ingest_file(path, source=str(path.relative_to(folder))).chunks
        except Exception as exc:
            print(f"skipped {path}: {exc}")
    print(f"{len(files)} files, {total} chunks, {svc.store.count()} in collection")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/docs")
