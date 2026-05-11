import uuid

from sqlalchemy import delete

from backend.db.models import DocumentChunk
from backend.db.session import get_async_session
from backend.retrieval.hybrid_search import HybridSearcher
from backend.services.protocols import VectorStore
from backend.services.vector_store import PgVectorStore

_FAKE_EMBEDDING = [1.0] + [0.0] * 1535


# ── Protocol compliance (no DB needed) ────────────────────────────────────────

def test_pgvector_store_satisfies_protocol():
    assert isinstance(PgVectorStore(), VectorStore)


# ── PgVectorStore (requires running DB) ───────────────────────────────────────

async def test_vector_store_search_returns_inserted_chunk():
    unique_content = f"Integration retrieval test {uuid.uuid4()}"
    content_hash = f"retrieval_test_{uuid.uuid4().hex}"

    async with get_async_session() as session:
        session.add(DocumentChunk(
            content=unique_content,
            embedding=_FAKE_EMBEDDING,
            doc_metadata={"source": "retrieval_test", "url": "http://test", "title": "Test"},
            content_hash=content_hash,
        ))

    results = await PgVectorStore().search(_FAKE_EMBEDDING, k=10, filter={"source": "retrieval_test"})

    async with get_async_session() as session:
        await session.execute(
            delete(DocumentChunk).where(DocumentChunk.content_hash == content_hash)
        )

    assert any(r.content == unique_content for r in results)
    assert all(r.score >= 0.0 for r in results)


async def test_vector_store_filter_excludes_other_sources():
    content_hash = f"filter_test_{uuid.uuid4().hex}"

    async with get_async_session() as session:
        session.add(DocumentChunk(
            content=f"Filter exclusion test {uuid.uuid4()}",
            embedding=_FAKE_EMBEDDING,
            doc_metadata={"source": "exclusive_test_source", "url": "http://test", "title": "T"},
            content_hash=content_hash,
        ))

    results = await PgVectorStore().search(_FAKE_EMBEDDING, k=20, filter={"source": "nonexistent_xyz"})

    async with get_async_session() as session:
        await session.execute(
            delete(DocumentChunk).where(DocumentChunk.content_hash == content_hash)
        )

    assert not any(r.metadata.get("source") == "exclusive_test_source" for r in results)


async def test_hybrid_search_returns_list():
    results = await HybridSearcher().search(
        query_text="MQTT protocol IoT device",
        query_embedding=_FAKE_EMBEDDING,
        k=5,
    )
    assert isinstance(results, list)
    for r in results:
        assert r.chunk_id
        assert isinstance(r.content, str)
        assert r.score >= 0.0
