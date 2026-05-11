import asyncio

import structlog
from sqlalchemy import text

from backend.db.session import get_async_session
from backend.services.protocols import SearchResult
from backend.services.vector_store import PgVectorStore

log = structlog.get_logger()

_RRF_K = 60  # standard RRF constant — larger value flattens score differences


class HybridSearcher:
    def __init__(self) -> None:
        self._vector_store = PgVectorStore()

    async def search(
        self,
        query_text: str,
        query_embedding: list[float],
        k: int = 10,
        filter: dict | None = None,
    ) -> list[SearchResult]:
        dense, sparse = await asyncio.gather(
            self._dense_search(query_embedding, k, filter),
            self._sparse_search(query_text, k, filter),
        )

        rrf_scores: dict[str, float] = {}
        all_results: dict[str, SearchResult] = {}

        for rank, result in enumerate(dense):
            all_results[result.chunk_id] = result
            rrf_scores[result.chunk_id] = (
                rrf_scores.get(result.chunk_id, 0.0) + 1.0 / (_RRF_K + rank + 1)
            )

        for rank, result in enumerate(sparse):
            if result.chunk_id not in all_results:
                all_results[result.chunk_id] = result
            rrf_scores[result.chunk_id] = (
                rrf_scores.get(result.chunk_id, 0.0) + 1.0 / (_RRF_K + rank + 1)
            )

        fused = [
            SearchResult(
                chunk_id=cid,
                content=all_results[cid].content,
                metadata=all_results[cid].metadata,
                score=score,
            )
            for cid, score in rrf_scores.items()
        ]
        fused.sort(key=lambda r: r.score, reverse=True)

        log.info(
            "hybrid_search",
            dense=len(dense),
            sparse=len(sparse),
            fused=len(fused),
            top_score=fused[0].score if fused else 0.0,
        )
        return fused[:k]

    async def _dense_search(
        self, embedding: list[float], k: int, filter: dict | None
    ) -> list[SearchResult]:
        return await self._vector_store.search(embedding, k=k, filter=filter)

    async def _sparse_search(
        self, query_text: str, k: int, filter: dict | None
    ) -> list[SearchResult]:
        # Filter keys are trusted internal identifiers (e.g. "source", "url"), not user input.
        # Values are parameterized to prevent injection.
        filter_clause = ""
        params: dict = {"query": query_text, "limit": k}
        if filter:
            conditions = []
            for i, (key, value) in enumerate(filter.items()):
                param_key = f"fv{i}"
                conditions.append(f"doc_metadata->>'{key}' = :{param_key}")
                params[param_key] = str(value)
            filter_clause = "AND " + " AND ".join(conditions)

        sql = text(f"""
            SELECT id, content, doc_metadata,
                ts_rank(to_tsvector('english', content),
                        plainto_tsquery('english', :query)) AS score
            FROM document_chunks
            WHERE to_tsvector('english', content) @@ plainto_tsquery('english', :query)
            {filter_clause}
            ORDER BY score DESC
            LIMIT :limit
        """)

        async with get_async_session() as session:
            rows = await session.execute(sql, params)
            return [
                SearchResult(
                    chunk_id=str(row.id),
                    content=row.content,
                    metadata=row.doc_metadata,
                    score=float(row.score),
                )
                for row in rows
            ]
