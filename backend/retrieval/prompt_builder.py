from pathlib import Path

from backend.services.protocols import SearchResult

_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


class PromptBuilder:
    def __init__(self) -> None:
        self._system = (_PROMPTS_DIR / "system_prompt.txt").read_text(encoding="utf-8").strip()
        self._answer_template = (_PROMPTS_DIR / "answer_prompt.txt").read_text(encoding="utf-8").strip()

    def build_messages(self, query: str, chunks: list[SearchResult]) -> list[dict]:
        context = self._format_context(chunks)
        user_content = self._answer_template.format(context=context, question=query)
        return [
            {"role": "system", "content": self._system},
            {"role": "user", "content": user_content},
        ]

    def _format_context(self, chunks: list[SearchResult]) -> str:
        parts = []
        for i, chunk in enumerate(chunks, 1):
            title = chunk.metadata.get("title", "")
            url = chunk.metadata.get("url", "")
            header = f"[{i}] {title} — {url}" if (title or url) else f"[{i}]"
            parts.append(f"{header}\n{chunk.content}")
        return "\n\n".join(parts)
