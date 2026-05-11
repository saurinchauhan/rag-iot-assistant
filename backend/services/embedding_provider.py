import structlog
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from backend.app.config import settings
from backend.services.protocols import EmbeddingProvider  # noqa: F401 — Protocol ref

log = structlog.get_logger()


class OpenAIEmbeddingProvider:
    """Implements EmbeddingProvider Protocol."""

    def __init__(self) -> None:
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_embedding_model
        self._dimensions = settings.openai_embedding_dimensions

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        log.debug("embedding_request", count=len(texts), model=self._model)
        response = await self._client.embeddings.create(
            model=self._model,
            input=texts,
            dimensions=self._dimensions,
        )
        log.debug(
            "embedding_response",
            tokens=response.usage.total_tokens,
            count=len(response.data),
        )
        return [item.embedding for item in response.data]
