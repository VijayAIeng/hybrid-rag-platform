<p align="center">
  <img src="docs/images/hero.svg" alt="Enterprise RAG" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Qdrant-1.12-DC244C?style=for-the-badge&logo=qdrant&logoColor=white" alt="Qdrant">
  <img src="https://img.shields.io/badge/Next.js-14-000000?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js">
  <img src="https://img.shields.io/badge/Qwen3.5--4B-local-8B5CF6?style=for-the-badge" alt="Qwen3.5-4B">
  <img src="https://img.shields.io/badge/tests-22_unit_tests-34D399?style=for-the-badge" alt="Tests">
</p>

# Enterprise RAG

**A retrieval-augmented generation system I built from the ingestion layer up. It answers questions about your own documents with a 4B parameter model running on my machine, and every answer comes with numbered citations and page numbers.**

I did not want another "upload a PDF and call an API" demo. I wanted to own every stage between a raw file and a cited answer: parsing, chunking, two kinds of embeddings, a vector database tuned by hand, rank fusion, a cross-encoder reranker, prompt construction, token streaming, and a way to measure whether any of it works.

<p align="center">
  <img src="docs/images/query-pipeline-animated.gif" alt="Animated walkthrough of the query pipeline" width="100%">
</p>

---

## Table of Contents

1. [Why I built this](#why-i-built-this)
2. [See it working](#see-it-working)
3. [What is inside](#what-is-inside)
4. [System architecture](#system-architecture)
5. [Ingestion pipeline](#ingestion-pipeline)
6. [Chunking strategy](#chunking-strategy)
7. [Query pipeline](#query-pipeline)
8. [Hybrid search and Reciprocal Rank Fusion](#hybrid-search-and-reciprocal-rank-fusion)
9. [The four models and why each one is there](#the-four-models-and-why-each-one-is-there)
10. [Qdrant collection design](#qdrant-collection-design)
11. [Generation and streaming](#generation-and-streaming)
12. [Engineering decisions](#engineering-decisions)
13. [Evaluation](#evaluation)
14. [Scale testing](#scale-testing)
15. [Tech stack](#tech-stack)
16. [Project structure](#project-structure)
17. [Run it yourself](#run-it-yourself)
18. [API reference](#api-reference)
19. [Configuration](#configuration)
20. [Testing and CI](#testing-and-ci)
21. [Limitations and roadmap](#limitations-and-roadmap)
22. [What I learned](#what-i-learned)

---

## Why I built this

Most company knowledge sits in files nobody reads end to end: policies, manuals, specifications, research papers. People search them with Ctrl+F, which fails the moment the question uses different words than the document.

The usual fix is to send the files to a hosted LLM. For private documents that is a real problem, because the content leaves your machine. So I set myself a harder question:

> **How much answer quality can I get from a 4B parameter model running locally, if I put all my effort into retrieval?**

A small model cannot memorize anything, so it is only as good as the five passages I hand it. That makes retrieval the entire game, and it is why this project has more code in search than in generation. Every design choice below comes back to one goal: put the right five passages in front of the model, in the right order.

---

## See it working

### Chat with streamed, cited answers

I upload documents in the sidebar, ask a question, and watch the answer stream in. Citations like `[1]` are clickable and jump to the matching source.

![Enterprise RAG chat interface](Screenshots/1.png)

### Retrieved sources next to the answer

The right panel shows exactly which chunks the model saw, their page numbers and a relevance bar. When an answer looks wrong, I can see in seconds whether retrieval or generation failed.

![Enterprise RAG retrieved sources](Screenshots/2.png)

## RAG Testing Dataset

The following document was used as the source dataset for testing and evaluating the RAG pipeline.

- **Source Document:** [IT:IM Directive.pdf](https://github.com/VijayAIeng/hybrid-rag-platform/blob/main/IT%3AIM%20Directive.pdf)

The document includes predefined questions and their expected answers, which were used to evaluate the retrieval accuracy and response quality of the RAG system.

![Enterprise RAG retrieved sources](Screenshots/3.png)

---

## What is inside

| Area | What I implemented |
|---|---|
| Ingestion | PDF (per page), DOCX, TXT and Markdown loaders. Upload validation, 50 MB cap, content-hash document IDs |
| Chunking | Sentence-aware packer, about 180 words per chunk, 30 word overlap, page metadata preserved |
| Embeddings | Dense (BGE small, 384 dimensions) and sparse (BM25 through FastEmbed) for every chunk |
| Vector store | Qdrant with named dense and sparse vectors, HNSW, INT8 scalar quantization, keyword payload indexes |
| Retrieval | Hybrid search in one Qdrant request with server side Reciprocal Rank Fusion, then cross-encoder reranking |
| Conversation | Follow-up questions rewritten into standalone search queries before retrieval |
| Generation | Qwen3.5-4B through Hugging Face Transformers, thinking mode off, grounded and cited answers |
| Streaming | Server-Sent Events with four event types: sources, meta, token, done |
| Frontend | Next.js 14, React 18, TypeScript. Chat, document sidebar, source inspector |
| Evaluation | Hit@K, Recall@K, MRR, nDCG@K and latency across four retrieval strategies |
| Operations | Docker Compose, GitHub Actions CI, scale test on a Wikipedia stream |
| Backends | Local Qwen by default, or any OpenAI compatible server by changing one variable |

---

## System architecture

Three services talk to each other: a Next.js browser app, a FastAPI service that hosts the pipelines and models, and a Qdrant container that stores vectors. The embedder, reranker and LLM load inside the API process, so a question never leaves the machine.

![System architecture](docs/images/01-system-architecture.png)

---

## Ingestion pipeline

Uploading a document runs eight steps. Each step is a small function with a single job, which is what made it possible to unit test the chunker and the API without loading a single model.

![Ingestion pipeline](docs/images/02-ingestion-pipeline.png)

Two details here matter more than they look.

**Content-addressed IDs.** The document ID is the first 16 hex characters of the SHA-256 of the file bytes. Each chunk's point ID is `uuid5(doc_id : chunk_index)`. Uploading the same file twice overwrites the same points instead of duplicating them, so re-ingestion is safe and needs no cleanup job.

**Page-aware PDF loading.** The PDF loader returns one entry per page. Chunks inherit their page number, and that is how the interface can say "page 14" next to a citation.

---

## Chunking strategy

Fixed-size character splitting cuts sentences in half and produces chunks that start in the middle of a thought. I wrote a sentence-aware packer instead.

![Chunking strategy](docs/images/05-chunking.png)

| Parameter | Value | Reason |
|---|---|---|
| Unit | Words, not characters | Matches how the embedding model sees text and keeps sizes predictable |
| Chunk size | About 180 words | Large enough to hold a full idea, small enough that five chunks fit comfortably in the prompt |
| Overlap | 30 words | A fact sitting on a boundary still appears whole in at least one chunk |
| Smallest unit | One sentence | A sentence is cut only when it alone is longer than the chunk size |
| Paragraphs | Split on blank lines first | Headings and short paragraphs do not get glued into unrelated sentences |

The packer tracks how many fresh words it has added since the last flush. Without that counter, a chunk made entirely of carried-over overlap could be emitted, and the loop would never advance. Tests cover the empty input, size limit, overlap, no-lost-words and invalid-overlap cases.

---

## Query pipeline

A question passes through eleven steps. The first half is cheap and wide, the second half is expensive and narrow.

![Query pipeline](docs/images/03-query-pipeline.png)

| Step | What happens | Why it exists |
|---|---|---|
| 1 | Question plus the last 4 turns of history arrive | Context for follow-ups |
| 2 | If history exists, Qwen rewrites the message into a standalone query | "What about the second one?" is useless as a search string |
| 3 | The query is embedded twice: BGE (with its query prefix) and BM25 | One vector for meaning, one for exact terms |
| 4 | One Qdrant request runs two prefetch branches | Avoids two network round trips |
| 5 | Dense search returns 50 candidates | Semantic recall |
| 6 | BM25 search returns 50 candidates | Exact keyword recall |
| 7 | Reciprocal Rank Fusion merges both ranked lists | Combines two incomparable scorers |
| 8 | Cross-encoder rescores the fused candidates, top 5 kept | Precision where it matters |
| 9 | Prompt is built with numbered passages `[1]` to `[5]` | Makes citations possible |
| 10 | Qwen3.5-4B generates the answer | Grounded generation |
| 11 | Everything streams to the browser over SSE | Time to first token stays low |

An optional `department` filter is applied inside both Qdrant branches, so restricted searches never fetch and discard.

---

## Hybrid search and Reciprocal Rank Fusion

Dense and sparse retrieval fail in opposite ways, which is the reason to run both.

| Question type | Dense (meaning) | BM25 (keywords) |
|---|---|---|
| "How can an employee get system access?" when the document says "account authorization and provisioning" | Finds it | Misses it, no shared words |
| "What is policy number CIO 2150-P-01.4?" | Often drifts to general policy text | Finds the exact token |
| Paraphrased or conceptual questions | Strong | Weak |
| IDs, codes, names, numbers | Weak | Strong |

The two scorers produce numbers on unrelated scales, so adding them directly is meaningless. Reciprocal Rank Fusion ignores the scores and uses only the ranks:

```text
score(d) = sum over each ranked list of  1 / (k + rank(d))
```

![RRF worked example](docs/images/04-hybrid-rrf-example.png)

The example above uses k = 60, the value from the original RRF paper, so the arithmetic is readable. In this project the fusion runs inside Qdrant (`Fusion.RRF` over two `Prefetch` branches), so it happens next to the data in a single request.

---

## The four models and why each one is there

I split the work across four models. None of them is asked to do something it is bad at.

![Model stack](docs/images/06-model-stack.png)

| Model | Role | Size | Runs on | Why I chose it |
|---|---|---|---|---|
| `BAAI/bge-small-en-v1.5` | Dense embedding of chunks and queries | About 33M parameters, 384 dimensions | Sentence Transformers | Strong retrieval quality for its size. Small vectors keep Qdrant memory low and ingestion fast on CPU |
| `Qdrant/bm25` | Sparse keyword vectors | No neural weights | FastEmbed | Catches exact identifiers that embeddings blur. Adds almost no latency |
| `BAAI/bge-reranker-base` | Cross-encoder reranking of 50 candidates | About 278M parameters | Sentence Transformers | Reads query and passage together, so it judges relevance far better than comparing two separate vectors |
| `Qwen/Qwen3.5-4B` | Query rewriting and answer generation | About 4B parameters | Hugging Face Transformers | Small enough to run locally, capable enough to follow a grounded, cited prompt |

### Strategy: where each model sits in the funnel

| Stage | Candidates in | Candidates out | Model | Cost per query |
|---|---|---|---|---|
| First stage, dense | Whole collection | 50 | BGE small | One ANN lookup |
| First stage, sparse | Whole collection | 50 | BM25 | One inverted index lookup |
| Fusion | 100 hits | 50 | None (rank math) | Negligible |
| Rerank | 50 | 5 | bge-reranker-base | 50 forward passes, batch size 16 |
| Generation | 5 | Answer | Qwen3.5-4B | Up to 512 new tokens |

The cross-encoder is accurate but slow, so it never touches the whole collection. It only scores the 50 candidates the cheap stage already narrowed down. That is the general pattern: cheap models for recall, an expensive model for precision.

### BGE query prefix

BGE models are trained with an instruction prefix on the query side only. I add `Represent this sentence for searching relevant passages:` to queries and leave documents plain. Skipping this is a common silent quality loss.

---

## Qdrant collection design

![Qdrant collection design](docs/images/07-qdrant-collection.png)

| Setting | Value | Effect |
|---|---|---|
| Dense vector | 384 dimensions, cosine | Matches BGE small output |
| HNSW | `m = 16`, `ef_construct = 128`, query `hnsw_ef = 128` | Balanced recall and speed |
| Quantization | INT8 scalar, quantile 0.99, `always_ram` | Search index about 4x smaller in memory |
| Full vectors | `on_disk = True` | Used only for rescoring finalists |
| Rescoring | `rescore = True`, oversampling 2.0 | Recovers precision lost by quantization |
| Sparse vector | IDF modifier | Qdrant computes IDF, so ingestion stays stateless |
| Payload indexes | `doc_id`, `source`, `department` (keyword) | Fast filtering and deletion |

---

## Generation and streaming

### Prompt design

The system prompt has three rules: answer only from the numbered passages, cite them as `[1]` or `[2]`, and say so plainly when the answer is not in the documents. Each passage is labeled with its file name and page. If retrieval returns nothing, the model receives `(no relevant passages found)` and is expected to decline.

### Generation settings

| Parameter | Value | Note |
|---|---|---|
| Thinking mode | Off | Qwen3.5 thinks by default. Grounded answers do not need it, and it would add seconds of hidden tokens |
| Temperature | 0.7 | Qwen's recommended non-thinking setting |
| Top P | 0.8 | Same |
| Top K | 20 | Same |
| Max new tokens | 512 | Keeps answers concise |
| Query rewrite | Greedy decoding, 100 tokens | Rewrites should be deterministic |

### Streaming protocol

![Streaming sequence](docs/images/08-streaming-sequence.png)

The server sends the retrieved sources before the first token, so the source panel fills while the model is still thinking about its first word. Two latency numbers come back with each answer: `retrieval_ms` in the `meta` event and `total_ms` in the `done` event.

---

## Engineering decisions

These are the choices that took the most thought, and what each one buys.

| Decision | What I did | What it solves |
|---|---|---|
| Fusion inside the database | One `query_points` call with two `Prefetch` branches and `Fusion.RRF` | One round trip instead of two, no fusion code to maintain |
| Idempotent ingestion | SHA-256 document IDs and `uuid5` point IDs | Safe re-uploads, no duplicate chunks |
| Quantize but rescore | INT8 in RAM, float32 on disk, oversampling 2.0 | About 4x smaller index with quality recovered on the finalists |
| Think-tag safety net | `ThinkFilter` state machine on the token stream | If the model ever emits `<think>` blocks, they never reach the user, even when the tag is split across tokens |
| One generation at a time | A lock around `generate`, plus a warm-up call at startup | No GPU contention, and the first real question is not slow |
| Self-downloading model | `.complete` marker file, resumable `snapshot_download` | First start fetches the model, every later start touches no network |
| Swappable LLM backend | `LLM_BACKEND=local` or `openai` | Same pipeline works against vLLM, Ollama or a hosted API for comparison |
| Deduplicated metrics | Evaluation counts each source document once at its first rank | Several chunks from one file cannot inflate Hit@K or MRR |
| Lazy ML imports | Heavy libraries imported inside `build_services` | The test suite and CI run without torch |
| Typed multimodal messages | Plain chat turns converted to Qwen's typed-parts format | Qwen3.5 is a vision-language model and its template requires it |

---

## Evaluation

I treat retrieval quality as something to measure, not assume. `scripts/evaluate.py` runs a labelled question set through four strategies and reports the same metrics for each, so the value of every stage is visible.

### Strategies compared

| Strategy | What runs |
|---|---|
| Dense only | BGE vectors |
| BM25 only | Sparse vectors |
| Hybrid | Dense and BM25 fused with RRF |
| Hybrid + rerank | Hybrid, then cross-encoder on the 50 candidates |

### Metrics

| Metric | What it tells me |
|---|---|
| Hit@5 | Did a relevant document appear in the top 5 |
| Recall@5 | What share of the relevant documents appeared |
| MRR | How high the first relevant document ranked |
| nDCG@5 | Ranking quality across the whole top 5 |
| Average latency | Milliseconds per retrieval |

### Question set

I wrote questions against an EPA Access Control Procedure document, covering seven kinds of query so that each strategy is tested where it is weakest:

| Category | Example intent |
|---|---|
| Direct factual | A single stated fact |
| Exact numerical | A number, date or limit |
| Keyword | A policy ID or defined term |
| Semantic | Same meaning, different words |
| Multi-hop | Needs two passages combined |
| Scenario | "What should happen if..." |
| Unanswerable | The document does not contain the answer, the model must decline |

### Results

Run the evaluation on your own corpus and paste the generated table here:

```bash
python -m scripts.evaluate eval/questions.jsonl
```

| Strategy | Hit@5 | Recall@5 | MRR | nDCG@5 | Avg latency (ms) |
|---|---|---|---|---|---|
| Dense only | | | | | |
| BM25 only | | | | | |
| Hybrid (RRF) | | | | | |
| Hybrid + rerank | | | | | |

The script writes the same table to `eval/results.md`.

---

## Scale testing

`scripts/scale_test.py` streams English Wikipedia, chunks and indexes it with the same pipeline, and then measures query latency at the resulting collection size.

```bash
# index N chunks (streamed, nothing stored locally)
python -m scripts.scale_test load --chunks 100000

# p50, p95 and p99 latency for hybrid and hybrid + rerank
python -m scripts.scale_test latency --queries 200
```

I only claim a collection size after I have indexed and benchmarked it. The script prints indexing throughput in chunks per second while it loads, which gives a real number to extrapolate from before committing to a larger run.

---

## Tech stack

| Layer | Technology | Version |
|---|---|---|
| Frontend | Next.js, React, TypeScript | 14.2, 18.3, 5.6 |
| API | FastAPI, Uvicorn, Pydantic Settings | 0.115, 0.30, 2.5 |
| Vector database | Qdrant | 1.12 (Docker) |
| Dense embeddings | Sentence Transformers | 5.2 or newer |
| Sparse embeddings | FastEmbed | 0.7 or newer |
| Reranker | Sentence Transformers CrossEncoder | same package |
| LLM runtime | Hugging Face Transformers, PyTorch, Accelerate | Transformers 5.3 or newer |
| Document parsing | pypdf, python-docx | 5 or newer, 1.1 or newer |
| Streaming | Server-Sent Events | native |
| Testing | Pytest, HTTPX | 8.3 |
| CI | GitHub Actions | Python 3.11 |
| Containers | Docker, Docker Compose | n/a |

---

## Project structure

```text
enterprise-rag/
├── app/
│   ├── api/
│   │   ├── routes.py          ingest, chat (SSE), documents, health
│   │   └── schemas.py
│   ├── ingestion/
│   │   ├── loaders.py         PDF (per page), DOCX, TXT, MD
│   │   ├── chunker.py         sentence-aware packer
│   │   └── pipeline.py        embed and upsert in batches
│   ├── retrieval/
│   │   ├── embedder.py        BGE dense + BM25 sparse
│   │   ├── store.py           Qdrant collection, hybrid search, filters
│   │   ├── reranker.py        cross-encoder
│   │   └── retriever.py       two-stage orchestration
│   ├── generation/
│   │   ├── local_llm.py       Qwen3.5 on Transformers, streaming
│   │   ├── llm.py             optional OpenAI-compatible backend
│   │   ├── prompts.py         grounded answer and condense prompts
│   │   └── text_utils.py      ThinkFilter and message conversion
│   ├── evaluation/metrics.py  Hit@K, Recall@K, MRR, nDCG@K
│   ├── config.py              every tunable in one place
│   ├── services.py            builds and wires the components
│   └── main.py                FastAPI app
├── frontend/                  Next.js 14 chat, sidebar, source panel
├── scripts/                   download_models, ingest, evaluate, scale_test
├── tests/                     22 tests with fakes, no models needed
├── eval/                      labelled question sets
├── docs/images/               diagrams and screenshots
├── .github/workflows/ci.yml
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

---

## Run it yourself

### Requirements

- Python 3.12 (3.14 and newer are not supported yet, several ML wheels are missing)
- Node.js 18.17 or newer
- Docker Desktop
- About 10 GB of free disk for the Qwen weights, plus the smaller models
- Apple Silicon, an NVIDIA GPU, or a CPU with enough RAM

### 1. Clone and install

```bash
git clone https://github.com/<your-username>/enterprise-rag.git
cd enterprise-rag

python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env

cd frontend
cp .env.local.example .env.local
npm install
cd ..
```

Set `DEVICE` in `.env` to `cpu`, `cuda` or `mps`. This controls the embedder and reranker. The LLM places itself on CUDA or Apple Silicon automatically when available.

### 2. Start the three pieces

```bash
# Terminal 1: vector database
docker compose up -d qdrant

# Terminal 2: backend (the first start downloads Qwen3.5-4B, about 10 GB, once)
source .venv/bin/activate
uvicorn app.main:app --reload

# Terminal 3: frontend
cd frontend && npm run dev
```

| Service | URL |
|---|---|
| App | http://localhost:3000 |
| API docs | http://localhost:8000/docs |
| Qdrant dashboard | http://localhost:6333/dashboard |

### 3. Try it from the terminal

```bash
curl http://localhost:8000/api/health

curl -F "file=@data/docs/sample.pdf" http://localhost:8000/api/ingest

curl -N -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What is this document about?"}'
```

---

## API reference

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Status, number of indexed chunks, active model |
| GET | `/api/documents` | Indexed documents with chunk counts |
| POST | `/api/ingest` | Upload and index a file, optional `department` |
| DELETE | `/api/documents?source=` | Delete a document by file name |
| DELETE | `/api/documents/{doc_id}` | Delete a document by ID |
| POST | `/api/chat` | Ask a question, response is an SSE stream |

`/api/chat` accepts `message`, optional `history` and optional `department`. It emits `sources`, `meta`, `token` (many) and `done`.

---

## Configuration

Every value lives in `app/config.py` and can be overridden from `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `QDRANT_URL` | `http://localhost:6333` | Qdrant address |
| `COLLECTION` | `enterprise_docs` | Collection name |
| `DEVICE` | `cpu` | `cpu`, `cuda` or `mps` for embedder and reranker |
| `DENSE_MODEL` | `BAAI/bge-small-en-v1.5` | Dense embedder |
| `RERANKER_MODEL` | `BAAI/bge-reranker-base` | Cross-encoder |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `180` / `30` | Words per chunk and overlap |
| `CANDIDATE_K` / `FINAL_K` | `50` / `5` | Candidates per retriever and passages kept |
| `HNSW_EF` | `128` | Query-time search breadth |
| `LLM_BACKEND` | `local` | `local` or `openai` |
| `LLM_REPO` | `Qwen/Qwen3.5-4B` | Local model repository |
| `MAX_NEW_TOKENS` | `512` | Answer length cap |
| `HISTORY_TURNS` | `4` | Turns kept for follow-ups |
| `MAX_UPLOAD_MB` | `50` | Upload size limit |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed frontend origins |

---

## Testing and CI

```bash
pytest -v
```

| Test file | What it protects |
|---|---|
| `test_chunker.py` | Empty input, size limit, overlap, no lost words, invalid settings |
| `test_retriever.py` | Reranker reorders, rerank can be skipped, candidate pool follows settings |
| `test_metrics.py` | Hit, MRR, nDCG, duplicate chunks counted once |
| `test_llm_text.py` | Think-block removal across split tokens, message conversion |
| `test_api.py` | Streaming order, follow-up condensing, empty message, bad file type, ingest |

The suite uses fakes for the store, embedder and LLM, so it runs in seconds without models or Qdrant. GitHub Actions runs it on every push and pull request.

---

## Limitations and roadmap

| Area | Today | Next |
|---|---|---|
| File types | PDF, DOCX, TXT, MD | XLSX, CSV, JSON, HTML, PPTX, XML, each with its own loader |
| Scanned content | Not supported | OCR for scanned PDFs and images |
| Tables | Flattened into text | Table-aware extraction |
| Access control | Department filter only | Per-document RBAC and authentication |
| Query handling | Single rewrite | Routing and query expansion |
| Context | Top 5 passages as is | Context compression |
| Faithfulness | Manual inspection | Automated answer-groundedness scoring |
| Throughput | One generation at a time | Concurrent inference through a serving engine |
| Benchmarks | Methodology and scripts done | Published numbers on a larger corpus |

---

## What I learned

- **Retrieval decides the answer.** With a 4B model, a wrong passage produces a confident wrong answer. Most of my time went into search, not prompts.
- **Two retrievers beat one.** Meaning-based and keyword-based search miss different things, and rank fusion lets me keep both without tuning score weights.
- **A reranker earns its latency.** Spending compute on only 50 candidates gives a precision boost the first stage cannot reach.
- **Small details compound.** The query prefix, quantization with rescoring, overlap handling and think-tag filtering each look minor, and each one changes behavior in a real run.
- **Design for testing.** Keeping heavy imports lazy and components swappable meant I could test the logic without loading a model.

---

## License

MIT License.
