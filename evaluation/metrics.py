"""Pure metric functions — no I/O, no external calls."""


def recall_at_k(retrieved_contents: list[str], expected_keywords: list[str], k: int) -> float:
    """Fraction of expected keywords found anywhere in the top-k chunks (case-insensitive)."""
    if not expected_keywords:
        return 1.0
    combined = " ".join(retrieved_contents[:k]).lower()
    found = sum(1 for kw in expected_keywords if kw.lower() in combined)
    return found / len(expected_keywords)


def precision_at_k(retrieved_contents: list[str], expected_keywords: list[str], k: int) -> float:
    """Fraction of top-k chunks that contain at least one expected keyword."""
    if not expected_keywords or not retrieved_contents:
        return 0.0
    top_k = retrieved_contents[:k]
    relevant = sum(
        1 for content in top_k
        if any(kw.lower() in content.lower() for kw in expected_keywords)
    )
    return relevant / len(top_k)


def mean_reciprocal_rank(retrieved_contents: list[str], expected_keywords: list[str]) -> float:
    """Reciprocal rank of the first chunk containing any expected keyword."""
    for rank, content in enumerate(retrieved_contents, 1):
        if any(kw.lower() in content.lower() for kw in expected_keywords):
            return 1.0 / rank
    return 0.0


def groundedness(answer: str, retrieved_contents: list[str]) -> float:
    """Fraction of answer 4-grams present in the retrieved context."""
    if not answer or not retrieved_contents:
        return 0.0

    context = " ".join(retrieved_contents).lower()
    words = answer.lower().split()

    if len(words) < 4:
        # Fallback to word overlap for short answers
        answer_words = set(words)
        context_words = set(context.split())
        return len(answer_words & context_words) / len(answer_words)

    ngrams = [" ".join(words[i : i + 4]) for i in range(len(words) - 3)]
    found = sum(1 for ng in ngrams if ng in context)
    return found / len(ngrams)
