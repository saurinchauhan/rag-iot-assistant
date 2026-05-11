# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a RAG (Retrieval-Augmented Generation) assistant for IoT documentation. The core product is **retrieval quality**, not the chat UI. The system is designed to answer questions about IoT documentation (e.g., AWS IoT, MQTT) with grounded, cited answers.

## Architecture

The system is split into 4 major systems:

1. **Infrastructure** — Python 3.11+, PostgreSQL + pgvector, Pydantic settings, structlog
2. **Ingestion Pipeline** — crawl → extract → clean → chunk → embed → store (decoupled from the chat service)
3. **Retrieval + Chat Service** — FastAPI, similarity search via pgvector, prompt assembly, OpenAI LLM, streaming, citations
4. **Evaluation + Observability** — benchmark datasets, retrieval metrics (recall, precision, groundedness), structured logs

## Planned Directory Structure

```
rag-assistant/
├── backend/
│   ├── ingestion/      # crawler, parser, cleaner, chunker, embedder, indexer, pipeline
│   ├── retrieval/      # retriever, hybrid_search, reranker, prompt_builder, citation_builder, query_service
│   ├── api/            # chat, ingest, health, admin endpoints
│   ├── prompts/        # system_prompt.txt, answer_prompt.txt, citation_prompt.txt (not hardcoded in code)
│   ├── db/
│   ├── models/
│   └── services/
├── frontend/
├── evaluation/
│   ├── datasets/
│   ├── benchmark.py
│   ├── metrics.py
│   └── reports/
├── scripts/
├── tests/
├── docker/
└── requirements.txt
```

## Key Design Decisions

- **Ingestion is a separate pipeline** — never tightly coupled with the chat service
- **Chunking strategy is critical** — chunk quality directly determines retrieval quality and citation accuracy
- **Prompts are stored as files** in `prompts/`, not hardcoded throughout the codebase
- **No LangChain/LangGraph/AutoGen** — build retrieval primitives directly to maintain full control
- **Evaluation is built early**, not after the fact — use benchmark query sets with expected keywords/chunks

## Metadata Schema

Every stored chunk must include (stored in the `doc_metadata` JSONB column — `metadata` is reserved by SQLAlchemy):
```json
{
  "source": "aws_iot",
  "section": "device_shadows",
  "url": "...",
  "title": "...",
  "updated_at": "...",
  "doc_type": "documentation"
}
```

## Observability

Log at minimum: retrieval scores, chunk IDs retrieved, token usage, latency, failed crawls.

## Development Order

Phase 1 → Infrastructure → Phase 2 → Ingestion → Phase 3 → Retrieval → Phase 4 → Chat API → Phase 5 → Evaluation → Phase 6 → Frontend
