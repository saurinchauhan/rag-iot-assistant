import structlog
from sqlalchemy import select

from backend.db.models import DocumentChunk
from backend.db.session import get_async_session
from backend.ingestion.chunker import Chunk

log = structlog.get_logger()


class VectorIndexer:
    async def index_chunks(self, chunks: list[Chunk]) -> dict:
        inserted = 0
        skipped = 0

        async with get_async_session() as session:
            for chunk in chunks:
                meta = dict(chunk.doc_metadata)
                embedding = meta.pop("_embedding", None)

                existing = await session.scalar(
                    select(DocumentChunk.id).where(
                        DocumentChunk.content_hash == chunk.content_hash
                    )
                )
                if existing is not None:
                    skipped += 1
                    continue

                session.add(
                    DocumentChunk(
                        content=chunk.content,
                        embedding=embedding,
                        doc_metadata=meta,
                        content_hash=chunk.content_hash,
                    )
                )
                inserted += 1

        log.info("indexing_complete", inserted=inserted, skipped=skipped)
        return {"inserted": inserted, "skipped": skipped}
