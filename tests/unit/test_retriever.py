from backend.retrieval.citation_builder import CitationBuilder
from backend.retrieval.prompt_builder import PromptBuilder
from backend.retrieval.reranker import ScoreReranker
from backend.services.protocols import SearchResult


def _result(chunk_id: str, score: float, content: str = "content", **meta) -> SearchResult:
    return SearchResult(chunk_id=chunk_id, content=content, metadata=meta, score=score)


# ── ScoreReranker ──────────────────────────────────────────────────────────────

def test_reranker_filters_below_threshold():
    results = [_result("a", 0.8), _result("b", 0.3), _result("c", 0.6)]
    ranked = ScoreReranker(min_score=0.5, top_k=5).rerank(results)
    assert all(r.score >= 0.5 for r in ranked)
    assert len(ranked) == 2


def test_reranker_fallback_when_all_below_threshold():
    results = [_result("a", 0.2), _result("b", 0.1)]
    ranked = ScoreReranker(min_score=0.9, top_k=5).rerank(results)
    assert len(ranked) == 2


def test_reranker_respects_top_k():
    results = [_result(str(i), i / 10.0) for i in range(1, 8)]
    ranked = ScoreReranker(min_score=0.0, top_k=3).rerank(results)
    assert len(ranked) == 3
    assert ranked[0].score >= ranked[1].score >= ranked[2].score


def test_reranker_empty_input():
    assert ScoreReranker().rerank([]) == []


def test_reranker_preserves_descending_order():
    results = [_result("a", 0.5), _result("b", 0.9), _result("c", 0.7)]
    ranked = ScoreReranker(min_score=0.0, top_k=3).rerank(results)
    scores = [r.score for r in ranked]
    assert scores == sorted(scores, reverse=True)


# ── PromptBuilder ──────────────────────────────────────────────────────────────

def test_prompt_builder_returns_two_messages():
    chunks = [_result("a", 0.9, "MQTT is lightweight.", title="MQTT Guide", url="http://x.com")]
    messages = PromptBuilder().build_messages("What is MQTT?", chunks)
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"


def test_prompt_builder_embeds_context_in_user_message():
    chunks = [_result("a", 0.9, "MQTT uses pub/sub.", title="MQTT", url="http://x.com")]
    messages = PromptBuilder().build_messages("Explain MQTT", chunks)
    user_content = messages[1]["content"]
    assert "[1]" in user_content
    assert "MQTT uses pub/sub." in user_content


def test_prompt_builder_numbers_all_chunks():
    chunks = [_result("a", 0.9, "First."), _result("b", 0.8, "Second.")]
    messages = PromptBuilder().build_messages("question", chunks)
    assert "[1]" in messages[1]["content"]
    assert "[2]" in messages[1]["content"]


def test_prompt_builder_empty_chunks_still_returns_messages():
    messages = PromptBuilder().build_messages("question", [])
    assert len(messages) == 2


# ── CitationBuilder ────────────────────────────────────────────────────────────

def test_citation_builder_extracts_refs():
    chunks = [
        _result("a", 0.9, title="Doc A", url="http://a.com", section="Intro"),
        _result("b", 0.8, title="Doc B", url="http://b.com", section="QoS"),
    ]
    citations = CitationBuilder().extract("See [1] and [2] for details.", chunks)
    assert len(citations) == 2
    assert citations[0] == {"ref": 1, "title": "Doc A", "url": "http://a.com", "section": "Intro"}
    assert citations[1]["ref"] == 2


def test_citation_builder_ignores_out_of_range_refs():
    chunks = [_result("a", 0.9, title="Doc A", url="http://a.com")]
    citations = CitationBuilder().extract("See [1] and [5].", chunks)
    assert len(citations) == 1
    assert citations[0]["ref"] == 1


def test_citation_builder_deduplicates_refs():
    chunks = [_result("a", 0.9, title="Doc A", url="http://a.com")]
    citations = CitationBuilder().extract("[1] and again [1].", chunks)
    assert len(citations) == 1


def test_citation_builder_no_refs_returns_empty():
    citations = CitationBuilder().extract("No citations here.", [])
    assert citations == []


def test_citation_builder_preserves_section():
    chunks = [_result("a", 0.9, title="T", url="http://u.com", section="Device Shadows")]
    citations = CitationBuilder().extract("[1]", chunks)
    assert citations[0]["section"] == "Device Shadows"
