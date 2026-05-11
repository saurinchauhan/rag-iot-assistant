import json
import time

import structlog
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from backend.models.chat import ChatRequest, ChatResponse, Citation
from backend.retrieval.citation_builder import CitationBuilder
from backend.retrieval.query_service import QueryService
from backend.services.llm_provider import OpenAILLMProvider

router = APIRouter(prefix="/api/v1")
log = structlog.get_logger()


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    filter_dict = {"source": req.source_filter} if req.source_filter else None
    retrieve_result = await QueryService().retrieve(req.question, k=req.k, filter=filter_dict)
    llm = OpenAILLMProvider()

    if req.stream:
        return StreamingResponse(
            _stream_tokens(retrieve_result, llm),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    start = time.perf_counter()
    answer = await llm.complete(retrieve_result["messages"])
    total_latency = retrieve_result["latency_ms"] + round((time.perf_counter() - start) * 1000)

    citations = CitationBuilder().extract(answer, retrieve_result["chunks"])
    return ChatResponse(
        answer=answer,
        citations=[Citation(**c) for c in citations],
        chunks_retrieved=len(retrieve_result["chunks"]),
        latency_ms=total_latency,
    )


@router.post("/chat/debug")
async def chat_debug(req: ChatRequest):
    filter_dict = {"source": req.source_filter} if req.source_filter else None
    result = await QueryService().retrieve(req.question, k=req.k, filter=filter_dict)
    return {
        "query": result["query"],
        "latency_ms": result["latency_ms"],
        "chunks": [
            {
                "chunk_id": c.chunk_id,
                "score": round(c.score, 4),
                "section": c.metadata.get("section", ""),
                "url": c.metadata.get("url", ""),
                "content_preview": c.content[:300],
            }
            for c in result["chunks"]
        ],
    }


async def _stream_tokens(retrieve_result: dict, llm: OpenAILLMProvider):
    full_answer = ""
    async for token in llm.stream(retrieve_result["messages"]):
        full_answer += token
        yield f"data: {json.dumps({'token': token})}\n\n"

    citations = CitationBuilder().extract(full_answer, retrieve_result["chunks"])
    yield f"data: {json.dumps({'done': True, 'citations': citations})}\n\n"
