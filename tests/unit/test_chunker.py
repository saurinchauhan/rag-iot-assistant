from backend.ingestion.chunker import Chunk, SemanticChunker
from backend.ingestion.parser import ParsedDocument

# Replace with a real URL to test against live content
TEST_URL = "https://docs.aws.amazon.com/iot/latest/developerguide/what-is-aws-iot.html"


def _doc(sections: list[dict], title: str = "Test Doc") -> ParsedDocument:
    full_text = "\n\n".join(f"{s['heading']}\n{s['content']}" for s in sections)
    return ParsedDocument(url=TEST_URL, title=title, main_content=full_text, sections=sections)


def test_basic_chunking_produces_chunks():
    doc = _doc([
        {"heading": "Intro", "content": "MQTT is a lightweight messaging protocol. " * 20},
        {"heading": "QoS", "content": "QoS 0 is at most once. QoS 1 is at least once. QoS 2 is exactly once. " * 10},
    ])
    chunks = SemanticChunker(max_tokens=256, overlap_tokens=32).chunk_document(
        doc, {"url": TEST_URL, "source": "test"}
    )
    assert len(chunks) > 0
    for c in chunks:
        assert c.content
        assert c.content_hash
        assert "section" in c.doc_metadata


def test_section_name_preserved_in_metadata():
    doc = _doc([{"heading": "Device Shadows", "content": "A shadow stores device state. " * 30}])
    chunks = SemanticChunker(max_tokens=512).chunk_document(
        doc, {"url": TEST_URL, "source": "aws_iot"}
    )
    assert all(c.doc_metadata["section"] == "Device Shadows" for c in chunks)


def test_hash_is_deterministic():
    doc = _doc([{"heading": "Title", "content": "Content here. " * 30}])
    chunker = SemanticChunker()
    hashes1 = [c.content_hash for c in chunker.chunk_document(doc, {"url": TEST_URL, "source": "x"})]
    hashes2 = [c.content_hash for c in chunker.chunk_document(doc, {"url": TEST_URL, "source": "x"})]
    assert hashes1 == hashes2


def test_oversized_section_is_split():
    big = "The MQTT protocol uses a publish-subscribe model. " * 300  # ~1500 tokens
    doc = _doc([{"heading": "Overview", "content": big}])
    chunker = SemanticChunker(max_tokens=256, overlap_tokens=32)
    chunks = chunker.chunk_document(doc, {"url": TEST_URL, "source": "x"})
    assert len(chunks) > 1
    for c in chunks:
        assert len(chunker._encoder.encode(c.content)) <= 256 + 5  # small boundary tolerance


def test_tiny_sections_are_accumulated():
    doc = _doc([
        {"heading": "A", "content": "Short."},
        {"heading": "B", "content": "Also short."},
        {"heading": "C", "content": "A longer section with real content. " * 20},
    ])
    chunks = SemanticChunker(max_tokens=512).chunk_document(
        doc, {"url": TEST_URL, "source": "x"}
    )
    # Two tiny sections should merge; combined with C we get at most 2 chunks
    assert len(chunks) <= 2


def test_chunk_from_text_hash_equality():
    c1 = Chunk.from_text("hello world", {})
    c2 = Chunk.from_text("hello world", {})
    c3 = Chunk.from_text("different text", {})
    assert c1.content_hash == c2.content_hash
    assert c1.content_hash != c3.content_hash


def test_empty_sections_skipped():
    doc = _doc([
        {"heading": "Empty", "content": ""},
        {"heading": "Real", "content": "Some real content here. " * 20},
    ])
    chunks = SemanticChunker().chunk_document(doc, {"url": TEST_URL, "source": "x"})
    assert all(c.content.strip() for c in chunks)
