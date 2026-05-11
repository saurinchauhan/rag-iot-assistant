import structlog
from sqlalchemy import select

from backend.db.models import DocumentChunk
from backend.db.session import get_async_session
from backend.services.protocols import SearchResult

log = structlog.get_logger()


class PgVectorStore:
    async def search(
        self,
        embedding: list[float],
        k: int = 5,
        filter: dict | None = None,
    ) -> list[SearchResult]:
        async with get_async_session() as session:
            stmt = (
                select(
                    DocumentChunk,
                    (1 - DocumentChunk.embedding.cosine_distance(embedding)).label("score"),
                )
                .order_by(DocumentChunk.embedding.cosine_distance(embedding))
                .limit(k)
            )
            if filter:
                for key, value in filter.items():
                    stmt = stmt.where(DocumentChunk.doc_metadata[key].astext == str(value))

            rows = await session.execute(stmt)
            results = [
                SearchResult(
                    chunk_id=str(chunk.id),
                    content=chunk.content,
                    metadata=chunk.doc_metadata,
                    score=float(score),
                )
                for chunk, score in rows
            ]

        log.info(
            "vector_search",
            k=k,
            returned=len(results),
            top_score=results[0].score if results else 0.0,
        )
        return results

    async def store(self, chunks: list[dict]) -> None:
        raise NotImplementedError("Use VectorIndexer for storing chunks")
