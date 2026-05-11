from backend.ingestion.cleaner import TextCleaner


def test_nbsp_removed():
    assert " " not in TextCleaner().clean("hello world")


def test_multiple_blank_lines_collapsed():
    result = TextCleaner().clean("line1\n\n\n\n\nline2")
    assert "\n\n\n" not in result


def test_multiple_spaces_collapsed():
    assert "   " not in TextCleaner().clean("hello   world")


def test_short_noise_lines_removed():
    result = TextCleaner().clean("Real content here.\nAbc\nMore real content here.")
    assert "Abc" not in result


def test_empty_input():
    assert TextCleaner().clean("") == ""


def test_newlines_preserved():
    result = TextCleaner().clean("Paragraph one.\n\nParagraph two.")
    assert "\n" in result


def test_zero_width_space_removed():
    assert "​" not in TextCleaner().clean("hello​world")
