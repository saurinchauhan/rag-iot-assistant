from evaluation.metrics import groundedness, mean_reciprocal_rank, precision_at_k, recall_at_k


# ── recall_at_k ────────────────────────────────────────────────────────────────

def test_recall_all_keywords_found():
    contents = ["MQTT uses exactly once delivery via PUBREC PUBREL PUBCOMP"]
    assert recall_at_k(contents, ["exactly once", "PUBREC", "PUBREL", "PUBCOMP"], k=5) == 1.0


def test_recall_partial_keywords_found():
    contents = ["MQTT uses exactly once delivery via PUBREC"]
    result = recall_at_k(contents, ["exactly once", "PUBREC", "PUBREL", "PUBCOMP"], k=5)
    assert 0.0 < result < 1.0


def test_recall_no_keywords_found():
    contents = ["Unrelated content about something else entirely"]
    assert recall_at_k(contents, ["PUBREC", "PUBREL"], k=5) == 0.0


def test_recall_empty_keywords_returns_one():
    assert recall_at_k(["any content"], [], k=5) == 1.0


def test_recall_respects_k_cutoff():
    contents = ["PUBREC here", "PUBREL here", "PUBCOMP here"]
    result_k1 = recall_at_k(contents, ["PUBREC", "PUBREL", "PUBCOMP"], k=1)
    result_k3 = recall_at_k(contents, ["PUBREC", "PUBREL", "PUBCOMP"], k=3)
    assert result_k1 < result_k3


def test_recall_case_insensitive():
    contents = ["mqtt uses pubrec pubrel pubcomp"]
    assert recall_at_k(contents, ["PUBREC", "PUBREL"], k=5) == 1.0


# ── precision_at_k ─────────────────────────────────────────────────────────────

def test_precision_all_relevant():
    contents = ["has PUBREC", "has PUBREL", "has PUBCOMP"]
    assert precision_at_k(contents, ["PUBREC", "PUBREL", "PUBCOMP"], k=3) == 1.0


def test_precision_none_relevant():
    contents = ["Unrelated A", "Unrelated B"]
    assert precision_at_k(contents, ["PUBREC"], k=2) == 0.0


def test_precision_half_relevant():
    contents = ["Has PUBREC", "No match here"]
    assert precision_at_k(contents, ["PUBREC"], k=2) == 0.5


def test_precision_empty_keywords():
    assert precision_at_k(["any content"], [], k=5) == 0.0


def test_precision_empty_contents():
    assert precision_at_k([], ["PUBREC"], k=5) == 0.0


# ── mean_reciprocal_rank ───────────────────────────────────────────────────────

def test_mrr_first_chunk_relevant():
    assert mean_reciprocal_rank(["Has PUBREC"], ["PUBREC"]) == 1.0


def test_mrr_second_chunk_relevant():
    assert mean_reciprocal_rank(["No match", "Has PUBREC"], ["PUBREC"]) == 0.5


def test_mrr_third_chunk_relevant():
    result = mean_reciprocal_rank(["no", "no", "Has PUBREC"], ["PUBREC"])
    assert abs(result - 1 / 3) < 1e-9


def test_mrr_no_relevant_chunk():
    assert mean_reciprocal_rank(["No match", "Also no match"], ["PUBREC"]) == 0.0


def test_mrr_case_insensitive():
    assert mean_reciprocal_rank(["has pubrec"], ["PUBREC"]) == 1.0


# ── groundedness ───────────────────────────────────────────────────────────────

def test_groundedness_high_overlap():
    context = ["The MQTT broker manages publish subscribe topics for connected clients"]
    answer = "The MQTT broker manages publish subscribe topics"
    assert groundedness(answer, context) > 0.5


def test_groundedness_no_overlap():
    context = ["MQTT broker publishes messages to subscribers"]
    answer = "completely unrelated content with no overlap at all anywhere here"
    assert groundedness(answer, context) < 0.3


def test_groundedness_empty_answer():
    assert groundedness("", ["some context here"]) == 0.0


def test_groundedness_empty_context():
    assert groundedness("some answer text here", []) == 0.0


def test_groundedness_short_answer_uses_word_overlap():
    context = ["MQTT broker"]
    answer = "MQTT broker"
    assert groundedness(answer, context) == 1.0
