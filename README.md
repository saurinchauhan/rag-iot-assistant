# RAG IoT Documentation Assistant

A production-quality Retrieval-Augmented Generation (RAG) system for IoT documentation. Ask natural-language questions about MQTT, AWS IoT Core, device shadows, Greengrass, and more — get grounded, cited answers sourced directly from the documentation.

---

## Summary

This system crawls and indexes IoT documentation (AWS IoT Developer Guide, MQTT specification, etc.) into a PostgreSQL vector database, then answers questions by retrieving the most relevant documentation chunks and passing them to an LLM with strict grounding rules. Every answer includes citations linking back to the original source page.

The core design principle is that **retrieval quality determines answer quality**. The LLM cannot hallucinate facts because it is only given retrieved documentation as context and is explicitly instructed not to use prior knowledge. The system is built to be measurable — every ingestion run is benchmarked against a fixed question set with quantitative thresholds that must pass before the UI is considered production-ready.

---

## Architecture

```
 ╔══════════════════════════════════════════════════════════════════════════╗
 ║                         INGESTION PIPELINE                               ║
 ║  (runs offline via CLI — decoupled from the chat service)                ║
 ║                                                                           ║
 ║  URL(s)                                                                   ║
 ║   │                                                                       ║
 ║   ▼                                                                       ║
 ║  ┌──────────┐   robots.txt    ┌────────────┐   path-prefix               ║
 ║  │  Crawler │ ─────────────►  │  HttpFetcher│  lock + ext                ║
 ║  └──────────┘                 └────────────┘  filter                     ║
 ║        │  discovered URLs                                                 ║
 ║        ▼                                                                  ║
 ║  ┌────────────┐  sections[]  ┌─────────────┐  clean text                 ║
 ║  │ HTMLParser │ ───────────► │ TextCleaner │ ──────────►                 ║
 ║  └────────────┘              └─────────────┘                             ║
 ║                                                                           ║
 ║        ┌─────────────────────────────────────────────┐                   ║
 ║        │           SemanticChunker                    │                   ║
 ║        │                                              │                   ║
 ║        │  sections  ──►  tiny (<50 tok): accumulate  │                   ║
 ║        │            ──►  normal: one chunk per section│                  ║
 ║        │            ──►  large (>512 tok): sliding   │                   ║
 ║        │                 window with 64-tok overlap   │                   ║
 ║        │                                              │                   ║
 ║        │  each chunk: content + SHA-256 hash +        │                   ║
 ║        │              section/url/title metadata      │                   ║
 ║        └──────────────────────────┬──────────────────┘                   ║
 ║                                   │ Chunk[]                               ║
 ║                                   ▼                                       ║
 ║                        ┌─────────────────┐                               ║
 ║                        │  ChunkEmbedder  │  batches of 20                ║
 ║                        └────────┬────────┘                               ║
 ║                                 │                                         ║
 ║                        OpenAI Embeddings API                              ║
 ║                        text-embedding-3-small                             ║
 ║                        1536-dim vectors                                   ║
 ║                                 │                                         ║
 ║                                 ▼                                         ║
 ║                        ┌─────────────────┐                               ║
 ║                        │  VectorIndexer  │  SHA-256 deduplication        ║
 ║                        └────────┬────────┘  (skip if hash exists)        ║
 ║                                 │                                         ║
 ║                    ┌────────────▼────────────┐                           ║
 ║                    │   PostgreSQL + pgvector  │                           ║
 ║                    │   document_chunks table  │                           ║
 ║                    │   HNSW index (cosine)    │                           ║
 ║                    │   GIN index (JSONB meta) │                           ║
 ║                    └─────────────────────────┘                           ║
 ╚══════════════════════════════════════════════════════════════════════════╝

 ╔══════════════════════════════════════════════════════════════════════════╗
 ║                         RETRIEVAL + CHAT PIPELINE                        ║
 ║  (live — serves every API request)                                        ║
 ║                                                                           ║
 ║  User Question                                                            ║
 ║       │                                                                   ║
 ║       ▼                                                                   ║
 ║  ┌────────────────────────────────────────────────────────┐              ║
 ║  │                    QueryService                         │              ║
 ║  │                                                         │              ║
 ║  │  1. Embed query   ──────────────► OpenAI Embeddings     │              ║
 ║  │                                  text-embedding-3-small  │             ║
 ║  │                                                         │              ║
 ║  │  2. HybridSearcher (parallel)                           │              ║
 ║  │     ├── Dense search  ──────────► pgvector HNSW         │              ║
 ║  │     │   cosine similarity         cosine distance        │              ║
 ║  │     │                                                    │              ║
 ║  │     └── Sparse search ──────────► PostgreSQL FTS         │              ║
 ║  │         tsvector/tsquery          ts_rank score          │              ║
 ║  │                                                         │              ║
 ║  │  3. RRF Fusion                                          │              ║
 ║  │     score = Σ 1 / (60 + rank)                          │              ║
 ║  │     merges both result lists                            │              ║
 ║  │                                                         │              ║
 ║  │  4. ScoreReranker                                       │              ║
 ║  │     filter below threshold → top-k                      │              ║
 ║  │                                                         │              ║
 ║  │  5. PromptBuilder                                       │              ║
 ║  │     system_prompt.txt + answer_prompt.txt               │              ║
 ║  │     context: [1] Title — URL\n{content} ...             │              ║
 ║  └────────────────────────┬───────────────────────────────┘              ║
 ║                           │ messages[]                                    ║
 ║                           ▼                                               ║
 ║                  ┌─────────────────┐                                     ║
 ║                  │ OpenAILLMProvider│  gpt-4o-mini, temp=0.1             ║
 ║                  └────────┬────────┘  blocking or SSE stream             ║
 ║                           │ answer with [N] citations                     ║
 ║                           ▼                                               ║
 ║                  ┌─────────────────┐                                     ║
 ║                  │ CitationBuilder  │  regex [N] → source metadata        ║
 ║                  └────────┬────────┘                                     ║
 ║                           │                                               ║
 ║                    ChatResponse / SSE stream                              ║
 ╚══════════════════════════════════════════════════════════════════════════╝

 ╔══════════════════════════════════════════════════════════════════════════╗
 ║                              API LAYER                                    ║
 ║                                                                           ║
 ║   POST /api/v1/chat          ── blocking or SSE streaming                ║
 ║   POST /api/v1/chat/debug    ── retrieval-only (no LLM)                  ║
 ║   POST /api/v1/ingest        ── trigger background ingestion             ║
 ║   GET  /api/v1/admin/stats   ── chunk count by source                    ║
 ║   GET  /health               ── DB connectivity check                    ║
 ║   GET  /                     ── Alpine.js frontend (index.html)          ║
 ╚══════════════════════════════════════════════════════════════════════════╝

 ╔══════════════════════════════════════════════════════════════════════════╗
 ║                          EVALUATION PIPELINE                              ║
 ║  (run after every significant ingestion)                                  ║
 ║                                                                           ║
 ║  iot_benchmark.jsonl  ──►  QueryService  ──►  metrics.py                 ║
 ║  12 curated questions        retrieve k=5     recall@k                   ║
 ║  with expected keywords                       precision@k                ║
 ║                                               MRR                         ║
 ║                              + LLM (optional) groundedness               ║
 ║                                                                           ║
 ║  Thresholds: recall≥0.70  MRR≥0.60  groundedness≥0.40                   ║
 ║  Reports saved to: evaluation/reports/benchmark_YYYYMMDD_HHMMSS.json    ║
 ╚══════════════════════════════════════════════════════════════════════════╝
```

---

## Tech Stack

| Layer | Technology | Why |
|---|---|---|
| Language | Python 3.11 | Modern async support, type hints, match statements |
| Package manager | `uv` | 10–100x faster than pip, reproducible installs on M1 |
| API framework | FastAPI | Native async, Pydantic validation, SSE streaming, auto OpenAPI docs |
| Database | PostgreSQL 16 + pgvector | Single store for both vector and relational queries; no separate vector DB to operate |
| ORM | SQLAlchemy 2 async + asyncpg | Typed models, async session management, pgvector column type support |
| Migrations | Alembic | Schema versioning; raw SQL in migration files avoids pgvector import issues |
| Embeddings | OpenAI `text-embedding-3-small` | 1536-dim, cost-effective, strong retrieval performance |
| LLM | OpenAI `gpt-4o-mini` | Fast, cheap, factual at `temperature=0.1` |
| Token counting | tiktoken `cl100k_base` | Same encoding as the embedding model; exact token-aware chunking |
| HTML parsing | BeautifulSoup4 + lxml | Robust section extraction from AWS documentation structure |
| HTTP client | httpx AsyncClient | Native async, connection pooling, retry-compatible |
| Retry logic | tenacity | Exponential backoff on all OpenAI API calls |
| Logging | structlog | JSON in production, colored console in dev; structured key-value fields |
| Config | Pydantic v2 BaseSettings | `.env` file loading, computed fields for DB URLs, type-safe |
| Frontend | Alpine.js + vanilla HTML/CSS | Zero build step, 6KB CDN, covers all interactivity; no npm required |
| Testing | pytest + pytest-asyncio | Session-scoped event loop prevents asyncpg connection pool issues |
| Linting | ruff | Replaces flake8 + isort + pyupgrade in one fast tool |
| Containerisation | Docker Compose (linux/arm64) | ARM64 image for M1; 2 GB memory cap prevents OOM |

---

## Project Explanation

### 1. Ingestion Pipeline

The ingestion pipeline is a standalone async CLI (`python -m backend.ingestion.pipeline`) that is deliberately decoupled from the API server. It can be run manually or triggered via `POST /api/v1/ingest` (which queues it as a FastAPI `BackgroundTask`).

**Crawler** (`backend/ingestion/crawler.py`)
Starts from a seed URL and breadth-first discovers pages within the same path prefix (e.g. starting at `/iot/latest/developerguide/what-is-aws-iot.html` restricts crawling to `/iot/latest/developerguide/`). Respects `robots.txt`, filters out non-HTML content (`.pdf`, `.md`, images, scripts), and enforces a configurable delay between fetches.

**Parser** (`backend/ingestion/parser.py`)
Uses BeautifulSoup to extract the main content region of each page and split it into sections by heading (`<h1>`–`<h4>`). Returns a `ParsedDocument` with a `sections` list (each entry has `heading` and `content`) rather than a flat text blob. This section structure is the key input to the chunker.

**TextCleaner** (`backend/ingestion/cleaner.py`)
Normalises unicode (removes zero-width spaces, non-breaking spaces), collapses multiple blank lines, removes short noise lines (navigation fragments, single words), and collapses multiple spaces. Runs over both the main content and each section's content before chunking.

**SemanticChunker** (`backend/ingestion/chunker.py`)
The most critical component — chunk quality directly determines retrieval quality. Uses tiktoken (`cl100k_base`, the same encoding as `text-embedding-3-small`) for exact token counting.

Three-tier strategy:
- **Tiny sections** (<50 tokens): accumulated and merged with adjacent sections to avoid creating near-empty embeddings that pollute search results
- **Normal sections** (50–512 tokens): one chunk per section, preserving the heading boundary as a semantic unit
- **Oversized sections** (>512 tokens): sliding window split with 64-token overlap so multi-window queries can still find content near window boundaries

Every `Chunk` stores a SHA-256 hash of its content string. This hash is the deduplication key in the database — re-ingesting the same page produces no duplicate rows.

**Embedder** (`backend/ingestion/embedder.py`)
Calls the OpenAI Embeddings API in batches of 20 chunks (~40 KB text, ~120 KB vectors per batch). Sized for the 8 GB M1 constraint. Uses tenacity for exponential backoff on rate limits or transient errors.

**Indexer** (`backend/ingestion/indexer.py`)
For each chunk, executes a `SELECT WHERE content_hash = ?` before inserting. Skips the insert if the hash already exists. Returns `{"inserted": N, "skipped": M}` so the pipeline logs exactly how much new content was added.

---

### 2. Storage Layer

**`document_chunks` table** (`backend/db/models.py`)

```
id            UUID primary key
content       TEXT — raw chunk text
embedding     vector(1536) — pgvector column
doc_metadata  JSONB — source, section, url, title, doc_type, updated_at
content_hash  VARCHAR(64) UNIQUE — SHA-256 for deduplication
created_at    TIMESTAMP
updated_at    TIMESTAMP
```

Two indexes:
- **HNSW** (`vector_cosine_ops`, m=16, ef_construction=64) — approximate nearest-neighbour search. Chosen over IVFFlat because HNSW requires no training phase and works from the first inserted row.
- **GIN** on `doc_metadata` — accelerates JSONB filter queries like `WHERE doc_metadata->>'source' = 'aws_iot'`

The column is named `doc_metadata` rather than `metadata` because `metadata` is a reserved attribute name in SQLAlchemy's Declarative API that causes an `InvalidRequestError` at model definition time.

---

### 3. Retrieval Pipeline

**HybridSearcher** (`backend/retrieval/hybrid_search.py`)
Runs two searches in parallel via `asyncio.gather`:

1. **Dense search** — pgvector cosine similarity using the HNSW index. Returns top 2k results ranked by `1 - (embedding <=> query_embedding)`.

2. **Sparse search** — PostgreSQL full-text search using `to_tsvector` + `plainto_tsquery`. Returns top 2k results ranked by `ts_rank`. `plainto_tsquery` is used (not `to_tsquery`) because it handles arbitrary input without raising syntax errors.

Results are fused with **Reciprocal Rank Fusion (RRF)**:
```
score[chunk] += 1 / (60 + rank)   for each list the chunk appears in
```
RRF is rank-based rather than score-based, which avoids the calibration problem of combining cosine similarity (0–1) with BM25-like `ts_rank` (unbounded) on a single scale. The constant 60 is the standard RRF hyperparameter.

**ScoreReranker** (`backend/retrieval/reranker.py`)
Filters chunks below a minimum score threshold, then returns the top-k. Falls back to returning all results (sorted by score) if every chunk is below the threshold — this prevents returning an empty result set. For RRF scores (which are always < 0.05) the fallback always fires, making this a pure top-k selector. The threshold is meaningful for dense-only paths where cosine similarity is the score.

**PromptBuilder** (`backend/retrieval/prompt_builder.py`)
Loads prompt templates from `backend/prompts/*.txt` files at startup (not per-request). Context is formatted as numbered excerpts:
```
[1] Page Title — https://source-url.com
<chunk content>

[2] Another Title — https://other-url.com
<chunk content>
```
This numbered format is what the LLM uses for `[N]` citation references.

**CitationBuilder** (`backend/retrieval/citation_builder.py`)
Uses a regex `\[(\d+)\]` to extract citation references from the LLM answer. Maps each reference number back to the corresponding chunk's metadata to produce structured `Citation` objects with `ref`, `title`, `url`, and `section`.

---

### 4. API Layer

**`POST /api/v1/chat`** accepts `{ question, k, stream, source_filter }`. When `stream: true`, returns a Server-Sent Events stream:
- Per-token events: `data: {"token": "..."}\n\n`
- Final event: `data: {"done": true, "citations": [...]}\n\n`

When `stream: false`, returns a `ChatResponse` with the full answer, citations, chunk count, and total latency.

**`POST /api/v1/chat/debug`** skips the LLM and returns raw retrieval results — chunk IDs, scores, section names, and content previews. Used to diagnose retrieval quality without spending tokens.

**`POST /api/v1/ingest`** accepts `{ url, source, max_pages }` and queues an `IngestionPipeline().run()` call as a FastAPI `BackgroundTask`. Returns `{"status": "accepted"}` immediately.

**`GET /api/v1/admin/stats`** returns total chunk count and breakdown by source, useful for verifying ingestion completed successfully.

---

### 5. Frontend

A single `frontend/index.html` served by FastAPI's `StaticFiles`. Uses Alpine.js (loaded from CDN) for reactivity — no build step, no npm, no bundler. The `chatApp()` component handles:
- SSE streaming with incremental token rendering
- Blocking mode for simpler requests
- XSS prevention: all user input and LLM output is passed through `escape()` before being set as `innerHTML`
- Citation rendering with links to source documents
- Health check on page load that shows server status

---

## Why Implemented This Way

### No LangChain / LangGraph / AutoGen

LangChain and similar orchestration frameworks abstract away the retrieval primitives behind opaque chains. When retrieval quality is the core product metric, you need to instrument, measure, and tune every step — query embedding time, dense vs sparse score distributions, RRF fusion weights, chunk boundaries. Framework abstractions make this difficult and often impossible. Building the primitives directly means every component is measurable, replaceable, and debuggable.

### Protocols over Inheritance

All provider boundaries (`EmbeddingProvider`, `LLMProvider`, `VectorStore`, `ContentFetcher`) are defined as `typing.Protocol` with `@runtime_checkable`. This means:
- Swapping OpenAI for Anthropic or a local model requires implementing one method signature — no base class changes, no import cycles
- Protocol compliance is testable with `isinstance()` in unit tests without a running DB or API key
- The concrete implementations (`OpenAIEmbeddingProvider`, `PgVectorStore`) can be replaced in tests by any object with the right method signatures

### Ingestion Decoupled from Chat

The ingestion pipeline runs as a standalone CLI process, separate from the API server. This means:
- The API server never blocks on a crawl
- Ingestion can be run on a schedule or triggered manually without restarting the server
- The pipeline can be scaled or moved to a background worker (e.g. ARQ, Celery) without changing the API surface — the `POST /api/v1/ingest` endpoint just wraps whatever runs the pipeline

### Single Database for Vectors and Metadata

pgvector extends PostgreSQL rather than using a dedicated vector database (Pinecone, Weaviate, Qdrant). This means:
- JSONB metadata filters and vector similarity queries run in the same transaction
- No additional service to operate, no network hop between a vector store and a metadata store
- The HNSW index handles approximate nearest-neighbour search efficiently from the first row; no training step required (unlike IVFFlat which needs a minimum of `lists * 39` rows before building)

### Section-Aware Chunking

Pure sliding-window chunking splits text at arbitrary token boundaries, often mid-sentence or mid-paragraph. The semantic chunker splits at heading boundaries first, which preserves the semantic unit of each documentation section. This matters because a chunk about "Device Shadow Delta" should not be split from its heading — the heading is context the embedding model uses to position the vector in semantic space.

### Evaluation Before Shipping

The evaluation suite runs against a fixed benchmark of 12 domain-specific questions with expected keywords before the system is considered ready. This enforces a quality gate: if retrieval recall drops below 0.70 after re-ingesting data, the CI-equivalent signal fires immediately. Most RAG systems are built and shipped without any offline evaluation harness, which means quality regressions are only discovered through user complaints.

---

## Testing Strategy

The test suite is split into unit and integration layers with clear separation of concerns.

### Unit Tests (`tests/unit/`)

Run with no external dependencies — no database, no OpenAI key, no Docker. Cover:

- **`test_chunker.py`** — section boundary preservation, oversized section splitting, tiny section accumulation, hash determinism, empty section skipping
- **`test_cleaner.py`** — Unicode normalisation, noise line removal, blank line collapsing
- **`test_retriever.py`** — reranker threshold filtering, fallback behaviour, top-k ordering; prompt builder message structure and context numbering; citation builder regex extraction, out-of-range ref handling, deduplication
- **`test_metrics.py`** — all four metric functions with known inputs and expected outputs

These tests are fast (< 2s) and run in CI on every commit. They protect the pure logic layer from regressions introduced by refactoring.

### Integration Tests (`tests/integration/`)

Require a running PostgreSQL instance. Cover:

- **`test_ingestion.py`** — SHA-256 deduplication (same content inserted twice → second insert skipped), metadata round-trip through JSONB column, protocol compliance (`isinstance` checks)
- **`test_retrieval.py`** — vector store search returns the inserted chunk, JSONB source filter excludes other sources, hybrid search returns a valid result list
- **`test_chat_api.py`** — Pydantic validation errors (missing question, empty string, k out of range), ingest endpoint immediate acceptance, admin stats shape

All integration tests use `asyncio_default_test_loop_scope = "session"` and `asyncio_default_fixture_loop_scope = "session"` to share the asyncpg connection pool across the test session. Without this, each test function would create a new event loop, leaving asyncpg connections bound to dead loops in the pool and causing `Future attached to a different loop` errors on teardown.

---

## Evaluation Metrics

Run `make eval-fast` (no LLM, fast) or `make eval` (full with LLM) after every significant ingestion.

### Recall@k

```
recall@k = (keywords found in top-k chunks) / (total expected keywords)
```

Measures whether the retrieval system surfaces chunks containing the correct information. A recall@5 of 1.0 means all expected keywords for a question are present somewhere in the top 5 chunks. This is the primary metric — if relevant content isn't retrieved, the LLM cannot answer correctly regardless of prompt quality.

**Threshold: ≥ 0.70**

### Precision@k

```
precision@k = (chunks in top-k containing ≥1 expected keyword) / k
```

Measures how many of the retrieved chunks are relevant. High precision means the retrieval is focused — it is not returning noise chunks. Low precision with high recall means the system finds the answer but buries it among irrelevant results.

**No hard threshold — tracked for trend monitoring**

### Mean Reciprocal Rank (MRR)

```
MRR = 1 / rank_of_first_relevant_chunk
```

Measures how high in the ranked list the first relevant chunk appears. MRR of 1.0 means the very first result is always relevant. MRR of 0.5 means the first relevant chunk is typically at rank 2. This reflects the user experience for blocking (non-streaming) retrieval where the top result heavily influences the answer.

**Threshold: ≥ 0.60**

### Groundedness

```
groundedness = (answer 4-grams present in context) / (total 4-grams in answer)
```

Measures whether the LLM's answer is grounded in the retrieved context or contains hallucinated content. Computed by generating all 4-word n-grams from the answer and checking what fraction appear verbatim in the retrieved chunks. For answers shorter than 4 words, falls back to word-level overlap.

A groundedness of 0.40 means 40% of the answer's 4-grams are directly traceable to the retrieved context. This is a conservative lower bound — the system prompt explicitly instructs the LLM not to use prior knowledge, so groundedness scores above 0.60 are typical when retrieval quality is good.

**Threshold: ≥ 0.40** (only computed when `--no-llm` flag is not set)

### Benchmark Dataset

The benchmark is defined in `evaluation/datasets/iot_benchmark.jsonl`. Each entry contains:
```json
{
  "id": "mqtt_qos2",
  "question": "How does MQTT QoS 2 work?",
  "expected_keywords": ["exactly once", "PUBREC", "PUBREL", "PUBCOMP"],
  "source_filter": null
}
```

12 questions covering: MQTT QoS levels, MQTT broker, retained messages, Last Will and Testament, AWS IoT Core, device shadows, TLS certificates, rules engine, thing types, Greengrass, and IoT security. Questions are split between protocol-level (MQTT spec) and service-level (AWS IoT) to verify both ingestion sources contribute.

Reports are saved to `evaluation/reports/benchmark_YYYYMMDD_HHMMSS.json` and include per-question breakdowns alongside aggregate scores.

---

## Quick Start

```bash
# First time only
./scripts/setup.sh

# Every subsequent time
./scripts/start.sh

# Ingest documentation
./scripts/ingest.sh \
  --url https://docs.aws.amazon.com/iot/latest/developerguide/what-is-aws-iot.html \
  --source aws_iot --max-pages 80

# Run benchmark (retrieval only, no API cost)
make eval-fast

# Open the UI
open http://localhost:8000
```

## Common Commands

| Command | Description |
|---|---|
| `./scripts/start.sh` | Start Docker + run migrations + launch API server |
| `./scripts/ingest.sh --url URL --source NAME --max-pages N` | Crawl and index documentation |
| `make eval-fast` | Retrieval benchmark (no LLM, fast) |
| `make eval` | Full benchmark with LLM groundedness scoring |
| `make test-unit` | Run unit tests (no DB required) |
| `make test-integration` | Run integration tests (requires running DB) |
| `make test` | Run all tests with coverage report |
| `make lint` | Run ruff linter and format check |
| `make migrate-new msg="description"` | Create new Alembic migration |
| `./scripts/validate_phase1.sh` | Verify infrastructure is correctly set up |
| `./scripts/teardown.sh` | Stop and remove Docker containers |

## Environment Variables

Copy `.env.example` to `.env` and fill in:

```
OPENAI_API_KEY=sk-...          # required
OPENAI_CHAT_MODEL=gpt-4o-mini  # optional, default shown
CHUNK_SIZE=512                  # tokens per chunk
CHUNK_OVERLAP=64                # overlap between split chunks
EMBEDDING_BATCH_SIZE=20         # chunks per OpenAI API call
MIN_SCORE=0.5                   # reranker threshold
```
