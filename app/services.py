from dataclasses import dataclass

from app.config import Settings


@dataclass
class Services:
    settings: Settings
    store: object
    retriever: object
    pipeline: object
    llm: object


def build_services(settings: Settings) -> Services:
    # imported here so tests and tooling don't need the heavy ML libraries
    from app.ingestion.pipeline import IngestionPipeline
    from app.retrieval.embedder import Embedder
    from app.retrieval.reranker import Reranker
    from app.retrieval.retriever import Retriever
    from app.retrieval.store import VectorStore

    embedder = Embedder(settings)
    store = VectorStore(settings)
    store.ensure_collection()
    reranker = Reranker(settings)
    return Services(
        settings=settings,
        store=store,
        retriever=Retriever(embedder, store, reranker, settings),
        pipeline=IngestionPipeline(embedder, store, settings),
        llm=_build_llm(settings),
    )


def _build_llm(settings: Settings):
    if settings.llm_backend == "openai":
        from app.generation.llm import LLMClient
        return LLMClient(settings)
    from app.generation.local_llm import LocalLLM
    return LocalLLM(settings)
