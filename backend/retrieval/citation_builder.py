import re

from backend.services.protocols import SearchResult


class CitationBuilder:
    def extract(self, answer: str, chunks: list[SearchResult]) -> list[dict]:
        refs = sorted({int(m) for m in re.findall(r"\[(\d+)\]", answer)})
        citations = []
        for ref in refs:
            idx = ref - 1
            if 0 <= idx < len(chunks):
                chunk = chunks[idx]
                citations.append({
                    "ref": ref,
                    "title": chunk.metadata.get("title", ""),
                    "url": chunk.metadata.get("url", ""),
                    "section": chunk.metadata.get("section", ""),
                })
        return citations
