import structlog

from backend.ingestion.chunker import Chunk
from backend.services.protocols import EmbeddingProvider

log = structlog.get_logger()


class ChunkEmbedder:
    def __init__(self, provider: EmbeddingProvider, batch_size: int = 20) -> None:
        self._provider = provider
        self._batch_size = batch_size

    async def embed_chunks(self, chunks: list[Chunk]) -> list[Chunk]:
        result: list[Chunk] = []
        for i in range(0, len(chunks), self._batch_size):
            batch = chunks[i : i + self._batch_size]
            embeddings = await self._provider.embed([c.content for c in batch])
            for chunk, embedding in zip(batch, embeddings):
                result.append(
                    Chunk(
                        content=chunk.content,
                        content_hash=chunk.content_hash,
                        doc_metadata={**chunk.doc_metadata, "_embedding": embedding},
                    )
                )
            log.info("batch_embedded", batch_start=i, batch_size=len(batch))
        return result
