import json
import shutil
import time
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from app.api.schemas import ChatRequest, IngestResponse
from app.generation.prompts import build_messages, condense_messages
from app.ingestion.loaders import SUPPORTED

router = APIRouter(prefix="/api")


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.get("/health")
def health(request: Request):
    svc = request.app.state.services
    return {"status": "ok", "chunks": svc.store.count(),
            "llm": getattr(svc.llm, "name", "unknown")}


@router.post("/ingest", response_model=IngestResponse)
async def ingest(request: Request, file: UploadFile, department: str | None = None):
    svc = request.app.state.services
    ext = Path(file.filename or "").suffix.lower()
    if ext not in SUPPORTED:
        raise HTTPException(400, f"unsupported file type '{ext}'")

    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = Path(tmp.name)

    try:
        if tmp_path.stat().st_size > svc.settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(413, "file too large")
        result = await run_in_threadpool(
            svc.pipeline.ingest_file, tmp_path, file.filename, department)
    finally:
        tmp_path.unlink(missing_ok=True)

    return IngestResponse(doc_id=result.doc_id, source=result.source, chunks=result.chunks)


@router.delete("/documents/{doc_id}")
async def delete_document(request: Request, doc_id: str):
    svc = request.app.state.services
    await run_in_threadpool(svc.store.delete_doc, doc_id)
    return {"deleted": doc_id}


@router.get("/documents")
async def list_documents(request: Request):
    return await run_in_threadpool(request.app.state.services.store.list_sources)


@router.delete("/documents")
async def delete_source(request: Request, source: str):
    await run_in_threadpool(request.app.state.services.store.delete_source, source)
    return {"deleted": source}


@router.post("/chat")
async def chat(request: Request, req: ChatRequest):
    svc = request.app.state.services
    keep = svc.settings.history_turns * 2
    history = [t.model_dump() for t in req.history][-keep:]

    # follow-up questions ("what about the second one?") need to be rewritten
    # before they can be used as a search query
    query = req.message
    if history:
        query = await svc.llm.complete(condense_messages(req.message, history)) or req.message

    filters = {"department": req.department} if req.department else None
    t0 = time.perf_counter()
    hits = await run_in_threadpool(svc.retriever.retrieve, query, filters=filters)
    retrieval_ms = round((time.perf_counter() - t0) * 1000)

    async def events():
        yield sse("sources", [h.to_dict() for h in hits])
        yield sse("meta", {"retrieval_ms": retrieval_ms, "query": query})
        async for token in svc.llm.stream(build_messages(req.message, hits, history)):
            yield sse("token", token)
        yield sse("done", {"total_ms": round((time.perf_counter() - t0) * 1000)})

    return StreamingResponse(events(), media_type="text/event-stream")
