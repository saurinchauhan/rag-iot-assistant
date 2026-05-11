from backend.services.protocols import SearchResult


class ScoreReranker:
    def __init__(self, min_score: float = 0.5, top_k: int = 5) -> None:
        self._min_score = min_score
        self._top_k = top_k

    def rerank(self, results: list[SearchResult]) -> list[SearchResult]:
        if not results:
            return []
        filtered = [r for r in results if r.score >= self._min_score]
        if not filtered:
            filtered = list(results)  # fallback: never return empty if input is non-empty
        return sorted(filtered, key=lambda r: r.score, reverse=True)[: self._top_k]
