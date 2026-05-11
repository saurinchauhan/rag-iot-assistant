from fastapi import APIRouter
from sqlalchemy import func, select, text

from backend.db.models import DocumentChunk
from backend.db.session import get_async_session

router = APIRouter(prefix="/api/v1")


@router.get("/admin/stats")
async def stats():
    async with get_async_session() as session:
        total = await session.scalar(select(func.count()).select_from(DocumentChunk))
        # Raw SQL avoids SQLAlchemy parameterizing the JSONB key twice ($1 in SELECT,
        # $2 in GROUP BY), which PostgreSQL rejects as non-matching expressions.
        rows = await session.execute(
            text("""
                SELECT doc_metadata->>'source' AS source, COUNT(*) AS count
                FROM document_chunks
                GROUP BY doc_metadata->>'source'
                ORDER BY count DESC
            """)
        )
    return {
        "total_chunks": total,
        "by_source": [{"source": r.source, "count": r.count} for r in rows],
    }
