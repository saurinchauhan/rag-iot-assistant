import asyncio

import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from backend.app.config import settings

log = structlog.get_logger()


class HttpFetcher:
    """Implements ContentFetcher Protocol."""

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=30.0,
            headers={"User-Agent": "RAG-IoT-Bot/1.0 (educational research)"},
        )
        self._delay = settings.crawl_delay_seconds

    async def fetch(self, url: str) -> str:
        await asyncio.sleep(self._delay)
        return await self._fetch_with_retry(url)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=30))
    async def _fetch_with_retry(self, url: str) -> str:
        log.info("fetching_url", url=url)
        response = await self._client.get(url)
        response.raise_for_status()
        return response.text

    async def aclose(self) -> None:
        await self._client.aclose()
