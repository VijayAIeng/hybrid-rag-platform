<<<<<<< HEAD
# Enterprise RAG

Ask questions about your company documents and get answers with clickable citations. Everything runs locally: a hybrid retrieval pipeline over a Qdrant vector database, a cross-encoder reranker, a local Qwen3.5-4B model for generation, a FastAPI backend and a Next.js chat UI.

> **Screenshots go here.** Add `docs/images/chat.png` and reference it:
> `![Chat UI](docs/images/chat.png)`

The project is built to answer one question with measurements instead of claims: how much does each retrieval stage improve precision, and does it hold as the corpus grows toward millions of chunks? Scripts for both are included. Fill in the result tables below with numbers from your own runs.

---

## Contents

1. [Features](#features)
2. [Architecture](#architecture)
3. [Tech stack](#tech-stack)
4. [Models used](#models-used)
5. [Project layout](#project-layout)
6. [Requirements](#requirements)
7. [Setup](#setup)
8. [Run it](#run-it)
9. [Use it](#use-it)
10. [Test it](#test-it)
11. [Measure accuracy](#measure-accuracy)
12. [Measure scale](#measure-scale-toward-1m-chunks)
13. [How retrieval works](#how-retrieval-works)
14. [API reference](#api-reference)
15. [Configuration](#configuration)
16. [Troubleshooting](#troubleshooting)
17. [Design decisions](#design-decisions)
18. [Limitations and next steps](#limitations-and-next-steps)
19. [Publishing to GitHub](#publishing-to-github)

---

## Features

- Upload PDF, DOCX, TXT and MD files from the UI (drag and drop) or from the command line
- Hybrid search: dense embeddings + BM25 keywords, merged with Reciprocal Rank Fusion
- Cross-encoder reranking of the top 50 candidates down to 5
- Answers stream token by token and cite their sources as `[1]`, `[2]`; clicking a citation highlights the source passage
- Follow-up questions are rewritten into standalone search queries
- Local LLM (Qwen3.5-4B) auto-downloaded on first run; no external API and no API key
- Document library with per-document delete
- Retrieval evaluation (hit@k, recall@k, MRR, nDCG@k) comparing four strategies
- Scale test script that loads a real public corpus and reports p50/p95/p99 latency
- Unit tests and GitHub Actions CI

## Architecture

```
INGESTION
 file ─► loader ─► sentence chunker ─► dense embedding (bge-small) ─┐
 pdf/docx/        180 words,           BM25 sparse vector ──────────┴─► Qdrant
 txt/md           30 overlap                                           HNSW + int8 quantization

QUERY
 question ─► rewrite follow-up ─► embed ─► dense top-50 ─┐
              (local LLM)                  BM25 top-50  ─┴─► RRF fusion ─► cross-encoder ─► top-5
                                                                              rerank
                                                                                │
                              numbered context + citation prompt ─► Qwen3.5-4B ─► SSE stream ─► Next.js UI
```

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 14 (App Router), React 18, TypeScript |
| Backend | FastAPI, Uvicorn, Server-Sent Events |
| Vector database | Qdrant (HNSW index, int8 scalar quantization, payload indexes) |
| Dense embeddings | `BAAI/bge-small-en-v1.5` via sentence-transformers |
| Sparse embeddings | BM25 via fastembed (`Qdrant/bm25`) |
| Reranker | `BAAI/bge-reranker-base` cross-encoder |
| Generator | `Qwen/Qwen3.5-4B` via Hugging Face transformers, run in-process |
| Tests | pytest, GitHub Actions |

## Models used

Four models work together. The first three handle retrieval, which decides whether the right text reaches the LLM. The fourth writes the answer.

| # | Model | Role | Size | Used |
|---|---|---|---|---|
| 1 | `BAAI/bge-small-en-v1.5` | Dense embeddings: finds passages by meaning (384 dimensions) | ~130 MB | Ingestion (every chunk) and every query |
| 2 | `Qdrant/bm25` (fastembed) | Sparse keyword vectors: finds exact words, IDs, codes and names | tiny | Ingestion and every query |
| 3 | `BAAI/bge-reranker-base` | Cross-encoder reranker: rescores the top 50 candidates down to 5 | ~1 GB | Every query |
| 4 | `Qwen/Qwen3.5-4B` | Generator: writes the cited answer and rewrites follow-up questions | ~10 GB | Every chat message |

**1. Dense embedder (bge-small-en-v1.5).** Turns text into a vector so passages with similar meaning sit close together. It is the "meaning" half of hybrid search. Queries get bge's recommended instruction prefix; documents do not.

**2. BM25 (not a neural network).** A classic keyword scoring algorithm based on term frequency and rarity. It catches exact tokens that embeddings can miss. fastembed produces the sparse vectors, and Qdrant applies the IDF weighting on the server.

**3. Reranker (bge-reranker-base).** A cross-encoder reads the question and one passage together and outputs a relevance score. This is much more accurate than comparing two separate vectors, but too slow for the whole corpus, so it only sees the 50 fused candidates.

**4. Generator (Qwen3.5-4B).** Receives the 5 best passages plus the question and writes an answer with `[n]` citations. It also rewrites follow-ups such as "what about the second one?" into standalone search queries. Thinking mode is switched off through the chat template, and sampling follows the model card's non-thinking recommendation (temperature 0.7, top_p 0.8, top_k 20).

**Why this split?** Better retrieval improves answer accuracy more than a bigger LLM does, which is why `evaluate.py` compares retrieval strategies instead of LLMs.

**Changing models**

| To change | How |
|---|---|
| Generator | Set `LLM_REPO` in `.env` (for example a smaller Qwen model if RAM is limited) |
| Embedder | Edit `dense_model` and `dense_dim` in `app/config.py`, then delete the Qdrant collection and re-ingest (old vectors will not match) |
| Reranker | Edit `reranker_model` in `app/config.py` |

All models are cached under `./models/`, so the project runs offline after the first download. Check what is on disk with `du -sh models/*`.

## Project layout

```
enterprise-rag/
├── app/
│   ├── config.py              settings (env vars)
│   ├── models.py              Hit dataclass
│   ├── services.py            wires all components together
│   ├── main.py                FastAPI app factory + CORS
│   ├── api/                   routes and request schemas
│   ├── ingestion/             loaders, chunker, pipeline
│   ├── retrieval/             embedder, vector store, reranker, retriever
│   ├── generation/            local Qwen LLM, prompts, stream filter
│   ├── evaluation/            retrieval metrics
│   └── static/index.html      minimal fallback UI served at :8000
├── frontend/                  Next.js app (the main UI, :3000)
│   ├── app/                   layout, page, styles
│   ├── components/            Chat, Sidebar (upload + library), Sources
│   └── lib/api.ts             typed API client + SSE reader
├── scripts/
│   ├── download_models.py     pre-download every model
│   ├── ingest.py              index a folder
│   ├── evaluate.py            compare retrieval strategies
│   └── scale_test.py          bulk load + latency benchmark
├── tests/                     pytest suite (uses fakes, no models needed)
├── eval/                      your labelled questions go here
├── data/docs/                 put documents here
├── docker-compose.yml         Qdrant (and optional API container)
├── requirements.txt
└── .env.example
```

## Requirements

| Item | Needed |
|---|---|
| Python | 3.11 or 3.12 (**not** 3.14/3.15: ML wheels are missing) |
| Node.js | 18.17 or newer |
| Docker Desktop | for Qdrant |
| Disk | ~15 GB free (Qwen3.5-4B is about 10 GB, plus other models) |
| RAM / GPU | see below |

**Memory for the local LLM.** Qwen3.5-4B has about 5B parameters, so it needs roughly 10 GB in bf16.

| Machine | Result |
|---|---|
| NVIDIA GPU, 10 GB+ VRAM | Fast. Set `DEVICE=cuda` |
| Apple Silicon, 16 GB+ unified memory | Works (uses MPS). Set `DEVICE=mps`. Close other apps |
| Apple Silicon, 8 GB | Will not fit |
| CPU only, 16 GB+ RAM | Works but slow (a few tokens per second) |

## Setup

Run these once, from the project folder.

```bash
# 1. Python environment
python3.12 -m venv .venv            # or python3.11
source .venv/bin/activate           # Windows: .venv\Scripts\activate
python --version                    # must print 3.11.x or 3.12.x
pip install --upgrade pip
pip install -r requirements.txt

# 2. Configuration
cp .env.example .env                # then edit DEVICE (cpu / mps / cuda)

# 3. Frontend dependencies
cd frontend
cp .env.local.example .env.local
npm install
cd ..
```

Optional: download all models now instead of on first start (~10 GB):

```bash
python -m scripts.download_models
```

Models are stored in `./models/` so the project can later run offline.

## Run it

You need **three terminals**, all started from the project folder.

**Terminal 1: vector database**

```bash
open -a Docker                      # macOS: make sure Docker Desktop is running
docker compose up -d qdrant
curl http://localhost:6333          # should print a JSON with a version
```

**Terminal 2: backend**

```bash
source .venv/bin/activate
uvicorn app.main:app
```

On the first start it downloads Qwen3.5-4B, loads it, and runs a warm-up. Wait until you see:

```
LLM ready on mps          (or cuda:0 / cpu)
INFO:     Application startup complete.
```

**Terminal 3: frontend**

```bash
cd frontend
npm run dev
```

Open **http://localhost:3000**.

To stop everything: `Ctrl+C` in terminals 2 and 3, then `docker compose down`.

Qdrant must be running every time you start the backend. If you see `Connection refused` on startup, it is not.

## Use it

1. Open http://localhost:3000
2. Drag one or more files onto the upload area. Each shows `✓ N chunks indexed` when done
3. Ask a question. Click a `[1]` badge in the answer to jump to its source passage
4. Ask a follow-up ("what about the second one?") to see query rewriting
5. Ask something not in your documents: it should say it could not find it

Command-line indexing of a whole folder:

```bash
python -m scripts.ingest data/docs
```

Supported types: `.pdf`, `.docx`, `.txt`, `.md`. Re-uploading the same file overwrites it instead of duplicating (IDs are derived from the content hash).

## Test it

### 1. Automated tests (no models, no database)

```bash
pytest -v
```

Expected: 22 tests, all `PASSED`. They cover the chunker, ranking metrics, the retriever's two-stage logic, the stream filter and the API (SSE order, follow-up rewriting, upload validation).

### 2. Smoke test of the running system

```bash
# backend alive, model loaded, how many chunks indexed
curl http://localhost:8000/api/health
# → {"status":"ok","chunks":0,"llm":"Qwen/Qwen3.5-4B"}

# list indexed documents
curl http://localhost:8000/api/documents

# upload a file from the terminal
curl -F "file=@data/docs/handbook.pdf" http://localhost:8000/api/ingest

# ask a question and watch the raw event stream
curl -N -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "How many days of paid leave do employees get?"}'
```

The chat stream sends `event: sources`, then `event: meta`, then many `event: token` lines, then `event: done`.

Interactive API docs with buttons for every endpoint: http://localhost:8000/docs

Inspect stored vectors and payloads: http://localhost:6333/dashboard

### 3. What a good manual test looks like

| Check | Expected |
|---|---|
| Question answered in your documents | Correct answer with `[n]` citations, right file and page in the Sources panel |
| Exact-term question (an ID, code or name) | Found, because BM25 handles exact tokens |
| Paraphrased question | Found, because dense search handles meaning |
| Question not in the documents | "I could not find this in the documents" |
| Follow-up using "it" or "that" | Answered in context |
| Delete a document in the library | Its chunks disappear from search |

## Measure accuracy

Create `eval/questions.jsonl` with 30 or more questions about **your** documents, one JSON object per line. `relevant_sources` must match the indexed file name exactly.

```json
{"question": "How many days of paid leave do employees get?", "relevant_sources": ["hr_policy.pdf"]}
{"question": "How do I reset my VPN password?", "relevant_sources": ["it_handbook.docx"]}
```

Tips: reword the question instead of copying the document's wording (tests semantic search), and include some questions built around exact terms (tests BM25).

```bash
python -m scripts.evaluate eval/questions.jsonl
```

The table prints in the terminal and is saved to `eval/results.md`.

### Results (fill in from your run)

Corpus: _N documents, M chunks_  ·  Questions: _Q_  ·  Hardware: _write it here_

| strategy | hit@5 | recall@5 | MRR | nDCG@5 | avg latency (ms) |
|---|---|---|---|---|---|
| dense only | | | | | |
| bm25 only | | | | | |
| hybrid (RRF) | | | | | |
| hybrid + rerank | | | | | |

Metrics are computed at document level: several chunks from one document count once, at the rank where the document first appears.

## Measure scale toward 1M chunks

```bash
# stream real English Wikipedia articles, chunk, embed and index them
python -m scripts.scale_test load --chunks 100000

# query latency on whatever is in the collection now
python -m scripts.scale_test latency --queries 200
```

Run 100k first to learn your ingest rate, then grow in steps. Embedding on CPU is slow; use `DEVICE=cuda` (or `mps`) for big runs. Report only the collection size you actually reached (check the Qdrant dashboard).

### Scale results (fill in from your run)

| chunks indexed | ingest rate (chunks/s) | p50 | p95 | p99 | RAM used by Qdrant |
|---|---|---|---|---|---|
| | | | | | |

### Why it can scale

| Concern | Choice |
|---|---|
| Search cost | HNSW (m=16, ef_construct=128): query time grows roughly logarithmically with corpus size |
| Memory | int8 scalar quantization: 10M chunks × 384 dims ≈ 3.8 GB in RAM instead of ≈ 15 GB. Full-precision vectors stay on disk |
| Quantization recall loss | Search uses `rescore=True` with 2× oversampling |
| Filtering | Keyword payload indexes on `doc_id`, `source`, `department` |
| Ingest throughput | Batched embedding and batched upserts; the bulk loader streams and never holds the corpus in memory |
| Reranker cost | Only the 50 fused candidates are reranked, independent of corpus size |
| Beyond one machine | Qdrant supports sharding and replication without app changes |

## How retrieval works

1. **Chunking.** Text is split into sentences and packed into ~180-word chunks. Sentences are never cut unless one exceeds the limit. Each chunk starts with the last 30 words of the previous one, so an answer on a boundary is still retrievable.
2. **Two indexes in one collection.** Each chunk gets a dense vector (meaning) and a BM25 sparse vector (exact words).
3. **Hybrid search.** Both searches return their top 50. Reciprocal Rank Fusion merges the two ranked lists by rank, which avoids having to normalise two unrelated score scales.
4. **Reranking.** A cross-encoder reads the question and each candidate together and keeps the best 5. It is precise but slow, so it only sees 50 candidates, never the whole corpus.
5. **Grounded generation.** The 5 passages are numbered in the prompt. The model must cite them and say so when the context does not contain the answer.

## API reference

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | status, chunk count, model name |
| GET | `/api/documents` | list indexed documents with chunk counts |
| POST | `/api/ingest` | upload one file (multipart field `file`, optional `department`) |
| DELETE | `/api/documents?source=NAME` | delete a document by file name |
| DELETE | `/api/documents/{doc_id}` | delete a document by content id |
| POST | `/api/chat` | ask a question; streams server-sent events |

`POST /api/chat` body: `{"message": "...", "history": [{"role": "user", "content": "..."}], "department": null}`

Stream events: `sources` (retrieved passages), `meta` (retrieval time, rewritten query), `token` (answer text pieces), `done` (total time).

## Configuration

Set in `.env` (see `.env.example`).

| Variable | Default | Meaning |
|---|---|---|
| `QDRANT_URL` | `http://localhost:6333` | vector database address |
| `COLLECTION` | `enterprise_docs` | collection name |
| `DEVICE` | `cpu` | `cpu`, `mps` (Apple) or `cuda` (NVIDIA), for embedder and reranker |
| `LLM_BACKEND` | `local` | `local` runs Qwen in-process; `openai` uses an OpenAI-compatible server |
| `LLM_REPO` | `Qwen/Qwen3.5-4B` | Hugging Face model id |
| `MAX_NEW_TOKENS` | `512` | answer length cap (lower it on CPU) |
| `HF_TOKEN` | empty | only needed for gated models |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | allowed frontend origins (JSON list) |

Retrieval knobs live in `app/config.py`: `chunk_size`, `chunk_overlap`, `candidate_k`, `final_k`, `hnsw_ef`. Change one, re-ingest, re-run `evaluate.py`, and compare.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Connection refused` on startup (qdrant_client) | Qdrant is not running. `open -a Docker`, then `docker compose up -d qdrant` |
| `No matching distribution found for fastembed` | Python is too new. Use 3.11 or 3.12 and recreate the venv |
| `model type qwen3_5 not recognized` | transformers is too old. `pip install -U "transformers>=5.3"` |
| Killed / out of memory while loading the model | Not enough RAM or VRAM (needs ~10 GB). Close apps, or use a bigger machine |
| Answers very slow | You are on CPU. Use a GPU/MPS, and lower `MAX_NEW_TOKENS` |
| UI shows "backend offline" | Backend not running, or the frontend origin is missing from `CORS_ORIGINS` |
| Upload says unsupported file type | Only pdf, docx, txt, md |
| Evaluate scores are all 0 | `relevant_sources` names do not match the indexed file names |
| Library list is empty after upload | Restart Qdrant with the compose file's version (1.12); the library uses its facet API |
| `pip install .` fails | Not needed. This project has no `pyproject.toml`; use `pip install -r requirements.txt` |

## Design decisions

**Why hybrid search?** Dense vectors capture meaning but miss exact tokens such as IDs and names; BM25 does the opposite. Fusing both is more robust than either alone. `evaluate.py` measures this on your data.

**Why RRF?** It merges by rank, so no score calibration between cosine similarity and BM25 is needed.

**Why a reranker?** A cross-encoder sees the query and passage together and is far more precise than comparing two independent embeddings, but is too slow for the full corpus. Retrieving wide and reranking narrow gives precision at bounded cost.

**Why Qdrant?** Native sparse + dense vectors, server-side fusion, quantization, payload indexes and sharding in one system.

**Why quantization with rescoring?** It cuts RAM about 4× while the rescore step recovers most of the recall lost to int8 compression.

**Why a local LLM?** Documents never leave the machine, which matters for enterprise data, and there are no API costs.

**Why is thinking mode off?** Qwen3.5 reasons before answering by default. RAG answers should be short and grounded, so it is disabled through the chat template, with a stream filter as a safety net.

**Why deterministic point IDs?** `uuid5(content_hash, chunk_index)` makes ingestion idempotent: re-uploading never creates duplicates.

## Limitations and next steps

- No authentication. The `department` field demonstrates metadata filtering, not real access control
- Tables and images inside PDFs are not parsed (text only)
- Evaluation is document-level, not passage-level
- One generation at a time per process; for many users, serve the model with vLLM and set `LLM_BACKEND=openai`
- Ideas: query routing, answer-faithfulness scoring, document-level permissions, a task queue for large uploads, OCR for scanned PDFs

## Publishing to GitHub

```bash
cd enterprise-rag
git init
git add .
git commit -m "Enterprise RAG: hybrid retrieval, local Qwen, Next.js UI"
git branch -M main
git remote add origin https://github.com/<your-username>/enterprise-rag.git
git push -u origin main
```

`models/`, `.env`, `node_modules/` and `.next/` are already in `.gitignore`, so the 10 GB model is not uploaded. After pushing, open the repository's **Actions** tab: the green check shows the tests passing on every push.

Make small commits as you improve things ("tune chunk size", "add eval results"). A real history looks far more credible than one giant commit.

**Screenshots to add under `docs/images/`:** the empty state, uploaded files with chunk counts, an answer with citations and the Sources panel, the terminal with `pytest -v` passing, the evaluation table, and the latency output. A 30-60 second screen recording linked at the top of this README is worth more than all of them.

## License

MIT (add a `LICENSE` file before publishing).
=======
# hybrid-rag-platform
>>>>>>> 4ef08c75e0964a527944a9450bc2a4fa80af37be
