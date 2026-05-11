import time

import structlog

from backend.retrieval.hybrid_search import HybridSearcher
from backend.retrieval.prompt_builder import PromptBuilder
from backend.retrieval.reranker import ScoreReranker
from backend.services.embedding_provider import OpenAIEmbeddingProvider
from backend.services.protocols import EmbeddingProvider, SearchResult

log = structlog.get_logger()


class QueryService:
    def __init__(
        self,
        embedder: EmbeddingProvider | None = None,
        min_score: float = 0.5,
        top_k: int = 5,
    ) -> None:
        self._embedder = embedder or OpenAIEmbeddingProvider()
        self._searcher = HybridSearcher()
        self._reranker = ScoreReranker(min_score=min_score, top_k=top_k)
        self._prompt_builder = PromptBuilder()

    async def retrieve(
        self, query: str, k: int = 5, filter: dict | None = None
    ) -> dict:
        start = time.perf_counter()

        embedding = (await self._embedder.embed([query]))[0]
        raw_results = await self._searcher.search(query, embedding, k=k * 2, filter=filter)
        ranked: list[SearchResult] = self._reranker.rerank(raw_results)[:k]
        messages = self._prompt_builder.build_messages(query, ranked)

        latency_ms = round((time.perf_counter() - start) * 1000)
        log.info(
            "retrieve_complete",
            query=query,
            chunks_retrieved=len(ranked),
            top_score=ranked[0].score if ranked else 0.0,
            latency_ms=latency_ms,
        )

        return {
            "chunks": ranked,
            "messages": messages,
            "query": query,
            "latency_ms": latency_ms,
        }
