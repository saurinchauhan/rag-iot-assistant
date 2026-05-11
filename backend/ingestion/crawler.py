from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
import structlog

from backend.services.protocols import ContentFetcher

log = structlog.get_logger()


class Crawler:
    def __init__(self, fetcher: ContentFetcher) -> None:
        self._fetcher = fetcher

    _SKIP_EXTENSIONS = {
        ".pdf", ".md", ".zip", ".tar", ".gz", ".png", ".jpg", ".jpeg",
        ".gif", ".svg", ".js", ".css", ".xml", ".json", ".txt",
    }

    async def discover(self, start_url: str, max_pages: int = 50) -> list[str]:
        parsed = urlparse(start_url)
        base_domain = f"{parsed.scheme}://{parsed.netloc}"
        # Lock crawler to the directory of the start URL (e.g. /iot/latest/developerguide/)
        start_path_prefix = parsed.path.rsplit("/", 1)[0] + "/"
        robots = await self._load_robots(base_domain)

        visited: set[str] = set()
        queue = [start_url]
        discovered: list[str] = []

        while queue and len(discovered) < max_pages:
            url = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)

            if not robots.can_fetch("RAG-IoT-Bot", url):
                log.info("robots_blocked", url=url)
                continue

            try:
                html = await self._fetcher.fetch(url)
                discovered.append(url)
                new_urls = self._extract_links(html, url, base_domain, start_path_prefix)
                queue.extend(u for u in new_urls if u not in visited)
            except Exception as e:
                log.warning("crawl_failed", url=url, error=str(e))

        log.info("discover_complete", start=start_url, pages=len(discovered))
        return discovered

    def _extract_links(
        self, html: str, base_url: str, base_domain: str, path_prefix: str
    ) -> list[str]:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "lxml")
        seen: set[str] = set()
        links: list[str] = []

        for a in soup.find_all("a", href=True):
            full_url = urljoin(base_url, a["href"]).split("#")[0].rstrip("?")
            p = urlparse(full_url)
            # Reject wrong domain, wrong path prefix, or non-HTML file extensions
            if f"{p.scheme}://{p.netloc}" != base_domain:
                continue
            if not p.path.startswith(path_prefix):
                continue
            suffix = p.path.rsplit(".", 1)[-1].lower() if "." in p.path.split("/")[-1] else ""
            if f".{suffix}" in self._SKIP_EXTENSIONS:
                continue
            if full_url not in seen:
                seen.add(full_url)
                links.append(full_url)

        return links

    async def _load_robots(self, base_domain: str) -> RobotFileParser:
        rp = RobotFileParser()
        rp.set_url(f"{base_domain}/robots.txt")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{base_domain}/robots.txt")
                rp.parse(resp.text.splitlines())
        except Exception:
            log.warning("robots_txt_unavailable", domain=base_domain)
        return rp
