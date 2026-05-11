from dataclasses import dataclass, field

import structlog
from bs4 import BeautifulSoup

log = structlog.get_logger()

HEADING_TAGS = ["h1", "h2", "h3", "h4"]
NOISE_TAGS = ["nav", "header", "footer", "aside", "script", "style", "noscript", "form"]
CONTENT_SELECTORS = [
    "article[role='main']",
    "main",
    "#main-content",
    ".main-content",
    "article",
    ".documentation",
    "#content",
]


@dataclass
class ParsedDocument:
    url: str
    title: str
    main_content: str
    sections: list[dict] = field(default_factory=list)
    doc_metadata: dict = field(default_factory=dict)


class HTMLParser:
    def parse(self, html: str, url: str) -> ParsedDocument:
        soup = BeautifulSoup(html, "lxml")

        for tag in soup.find_all(NOISE_TAGS):
            tag.decompose()

        title = self._extract_title(soup)
        main = self._find_main_content(soup)
        sections = self._extract_sections(main)
        full_text = main.get_text(separator="\n", strip=True)

        return ParsedDocument(
            url=url,
            title=title,
            main_content=full_text,
            sections=sections,
            doc_metadata={"url": url, "title": title, "doc_type": "documentation"},
        )

    def _extract_title(self, soup: BeautifulSoup) -> str:
        h1 = soup.find("h1")
        if h1:
            return h1.get_text(strip=True)
        title_tag = soup.find("title")
        return title_tag.get_text(strip=True) if title_tag else "Untitled"

    def _find_main_content(self, soup: BeautifulSoup):
        for selector in CONTENT_SELECTORS:
            element = soup.select_one(selector)
            if element:
                return element
        return soup.find("body") or soup

    def _extract_sections(self, element) -> list[dict]:
        sections: list[dict] = []
        current_heading = "Introduction"
        current_paragraphs: list[str] = []

        for tag in element.find_all(HEADING_TAGS + ["p", "pre", "ul", "ol"]):
            if tag.name in HEADING_TAGS:
                if current_paragraphs:
                    sections.append({
                        "heading": current_heading,
                        "content": "\n".join(current_paragraphs),
                    })
                    current_paragraphs = []
                current_heading = tag.get_text(strip=True)
            else:
                text = tag.get_text(separator=" ", strip=True)
                if text:
                    current_paragraphs.append(text)

        if current_paragraphs:
            sections.append({"heading": current_heading, "content": "\n".join(current_paragraphs)})

        return sections
