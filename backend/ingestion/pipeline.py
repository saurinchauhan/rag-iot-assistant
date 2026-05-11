import argparse
import asyncio

import structlog

from backend.app.config import settings
from backend.app.logging import configure_logging
from backend.ingestion.chunker import SemanticChunker
from backend.ingestion.cleaner import TextCleaner
from backend.ingestion.crawler import Crawler
from backend.ingestion.embedder import ChunkEmbedder
from backend.ingestion.indexer import VectorIndexer
from backend.ingestion.parser import HTMLParser
from backend.services.embedding_provider import OpenAIEmbeddingProvider
from backend.services.http_fetcher import HttpFetcher

log = structlog.get_logger()


class IngestionPipeline:
    def __init__(self) -> None:
        self._fetcher = HttpFetcher()
        self._crawler = Crawler(self._fetcher)
        self._parser = HTMLParser()
        self._cleaner = TextCleaner()
        self._chunker = SemanticChunker()
        self._embedder = ChunkEmbedder(
            provider=OpenAIEmbeddingProvider(),
            batch_size=settings.embedding_batch_size,
        )
        self._indexer = VectorIndexer()

    async def run(self, url: str, source: str, max_pages: int = 50) -> dict:
        log.info("pipeline_start", url=url, source=source, max_pages=max_pages)

        urls = await self._crawler.discover(url, max_pages=max_pages)
        log.info("crawl_discovered", count=len(urls))

        total: dict = {"inserted": 0, "skipped": 0, "failed": 0}

        for page_url in urls:
            try:
                html = await self._fetcher.fetch(page_url)
                parsed = self._parser.parse(html, page_url)
                parsed.main_content = self._cleaner.clean(parsed.main_content)
                for i, section in enumerate(parsed.sections):
                    parsed.sections[i]["content"] = self._cleaner.clean(section["content"])

                base_meta = {
                    **parsed.doc_metadata,
                    "source": source,
                    "updated_at": None,
                }
                chunks = self._chunker.chunk_document(parsed, base_meta)
                if not chunks:
                    continue

                embedded = await self._embedder.embed_chunks(chunks)
                stats = await self._indexer.index_chunks(embedded)
                total["inserted"] += stats["inserted"]
                total["skipped"] += stats["skipped"]
            except Exception as e:
                log.error("page_failed", url=page_url, error=str(e))
                total["failed"] += 1

        await self._fetcher.aclose()
        log.info("pipeline_complete", **total)
        return total


async def _main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="Ingest a documentation URL into pgvector")
    parser.add_argument("--url", required=True, help="Starting URL to crawl")
    parser.add_argument("--source", default="aws_iot", help="Source label (e.g. aws_iot, mqtt_org)")
    parser.add_argument("--max-pages", type=int, default=50, help="Max pages to crawl per run")
    args = parser.parse_args()

    result = await IngestionPipeline().run(args.url, args.source, args.max_pages)
    print(result)


if __name__ == "__main__":
    asyncio.run(_main())
