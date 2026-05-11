import hashlib
from dataclasses import dataclass, field

import structlog
import tiktoken

from backend.app.config import settings

log = structlog.get_logger()

# cl100k_base is the encoding used by text-embedding-3-small
_ENCODING = "cl100k_base"


@dataclass
class Chunk:
    content: str
    content_hash: str
    doc_metadata: dict = field(default_factory=dict)

    @classmethod
    def from_text(cls, text: str, meta: dict) -> "Chunk":
        return cls(
            content=text,
            content_hash=hashlib.sha256(text.encode()).hexdigest(),
            doc_metadata=meta,
        )


class SemanticChunker:
    """
    Section-aware chunking strategy:
    1. Split document by heading-delimited sections first
    2. Accumulate tiny sections (<50 tokens) into adjacent ones
    3. Slide-window split oversized sections (>max_tokens)

    Preserves semantic boundaries far better than pure sliding window.
    """

    def __init__(
        self,
        max_tokens: int | None = None,
        overlap_tokens: int | None = None,
    ) -> None:
        self.max_tokens = max_tokens or settings.chunk_size
        self.overlap_tokens = overlap_tokens or settings.chunk_overlap
        self._encoder = tiktoken.get_encoding(_ENCODING)

    def _count(self, text: str) -> int:
        return len(self._encoder.encode(text))

    def _split_by_tokens(self, text: str) -> list[str]:
        tokens = self._encoder.encode(text)
        chunks: list[str] = []
        start = 0
        while start < len(tokens):
            end = min(start + self.max_tokens, len(tokens))
            chunks.append(self._encoder.decode(tokens[start:end]))
            if end == len(tokens):
                break
            start += self.max_tokens - self.overlap_tokens
        return chunks

    def chunk_document(self, parsed_doc, base_meta: dict) -> list[Chunk]:
        sections = parsed_doc.sections or [
            {"heading": parsed_doc.title, "content": parsed_doc.main_content}
        ]

        chunks: list[Chunk] = []
        pending_text = ""
        pending_heading = ""

        for section in sections:
            heading = section.get("heading", "")
            content = section.get("content", "").strip()
            if not content:
                continue

            section_text = f"{heading}\n\n{content}" if heading else content
            token_count = self._count(section_text)

            if token_count <= 50:
                pending_text += f"\n\n{section_text}"
                pending_heading = pending_heading or heading
                continue

            if pending_text:
                combined = f"{pending_heading}\n\n{pending_text.strip()}"
                if self._count(combined) <= self.max_tokens:
                    chunks.append(Chunk.from_text(combined, {**base_meta, "section": pending_heading}))
                pending_text = ""
                pending_heading = ""

            if token_count <= self.max_tokens:
                chunks.append(Chunk.from_text(section_text, {**base_meta, "section": heading}))
            else:
                log.debug("section_oversized", heading=heading, tokens=token_count)
                for sub in self._split_by_tokens(section_text):
                    chunks.append(Chunk.from_text(sub, {**base_meta, "section": heading}))

        if pending_text:
            chunks.append(
                Chunk.from_text(pending_text.strip(), {**base_meta, "section": pending_heading})
            )

        log.info("chunking_complete", url=base_meta.get("url"), chunks=len(chunks))
        return chunks
