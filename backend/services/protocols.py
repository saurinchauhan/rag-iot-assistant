from dataclasses import dataclass
from typing import AsyncIterator, Protocol, runtime_checkable


@dataclass
class SearchResult:
    chunk_id: str
    content: str
    metadata: dict
    score: float


@runtime_checkable
class EmbeddingProvider(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


@runtime_checkable
class LLMProvider(Protocol):
    async def complete(self, messages: list[dict]) -> str: ...
    async def stream(self, messages: list[dict]) -> AsyncIterator[str]: ...


@runtime_checkable
class VectorStore(Protocol):
    async def search(
        self,
        embedding: list[float],
        k: int = 5,
        filter: dict | None = None,
    ) -> list[SearchResult]: ...

    async def store(self, chunks: list[dict]) -> None: ...


@runtime_checkable
class ContentFetcher(Protocol):
    async def fetch(self, url: str) -> str: ...
