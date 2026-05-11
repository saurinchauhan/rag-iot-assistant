import uuid

from sqlalchemy import select

from backend.db.models import DocumentChunk
from backend.db.session import get_async_session
from backend.ingestion.chunker import Chunk
from backend.ingestion.indexer import VectorIndexer
from backend.services.embedding_provider import OpenAIEmbeddingProvider
from backend.services.http_fetcher import HttpFetcher
from backend.services.protocols import ContentFetcher, EmbeddingProvider


# ── Protocol compliance (no DB or API needed) ──────────────────────────────────

def test_embedding_provider_satisfies_protocol():
    assert isinstance(OpenAIEmbeddingProvider(), EmbeddingProvider)


def test_http_fetcher_satisfies_protocol():
    assert isinstance(HttpFetcher(), ContentFetcher)


# ── Indexer deduplication (requires running DB) ────────────────────────────────

async def test_indexer_deduplicates_on_content_hash():
    unique = f"Test content {uuid.uuid4()}"
    meta = {"source": "test", "url": "http://test", "title": "Test", "doc_type": "test"}

    def make_chunk() -> Chunk:
        c = Chunk.from_text(unique, dict(meta))
        c.doc_metadata["_embedding"] = [0.0] * 1536
        return c

    indexer = VectorIndexer()

    first = await indexer.index_chunks([make_chunk()])
    assert first["inserted"] == 1
    assert first["skipped"] == 0

    second = await indexer.index_chunks([make_chunk()])
    assert second["inserted"] == 0
    assert second["skipped"] == 1


async def test_indexer_stores_metadata_correctly():
    unique = f"Metadata test {uuid.uuid4()}"
    meta = {
        "source": "test",
        "url": "http://test/page",
        "title": "Page Title",
        "section": "Overview",
        "doc_type": "documentation",
    }
    chunk = Chunk.from_text(unique, dict(meta))
    chunk.doc_metadata["_embedding"] = [0.0] * 1536

    await VectorIndexer().index_chunks([chunk])

    async with get_async_session() as session:
        row = await session.scalar(
            select(DocumentChunk).where(DocumentChunk.content_hash == chunk.content_hash)
        )

    assert row is not None
    assert row.doc_metadata["source"] == "test"
    assert row.doc_metadata["section"] == "Overview"
    assert row.doc_metadata["url"] == "http://test/page"
