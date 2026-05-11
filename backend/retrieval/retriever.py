import structlog

from backend.services.protocols import EmbeddingProvider, SearchResult, VectorStore

log = structlog.get_logger()


class DenseRetriever:
    def __init__(self, store: VectorStore, embedder: EmbeddingProvider) -> None:
        self._store = store
        self._embedder = embedder

    async def retrieve(
        self, query: str, k: int = 5, filter: dict | None = None
    ) -> list[SearchResult]:
        embedding = (await self._embedder.embed([query]))[0]
        results = await self._store.search(embedding, k=k, filter=filter)
        log.info("dense_retrieve", query=query, k=k, returned=len(results))
        return results
