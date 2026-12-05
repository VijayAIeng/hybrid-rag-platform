import pytest

from app.ingestion.chunker import split_text


def test_empty_text_gives_no_chunks():
    assert split_text("   \n\n ") == []


def test_short_text_is_one_chunk():
    assert split_text("One sentence. Another one.", size=50, overlap=5) == [
        "One sentence. Another one."
    ]


def test_chunks_respect_size_limit():
    text = " ".join(f"Sentence number {i} is here." for i in range(200))
    for chunk in split_text(text, size=40, overlap=8):
        assert len(chunk.split()) <= 40 + 8


def test_consecutive_chunks_overlap():
    text = " ".join(f"w{i}" for i in range(300)) + "."
    chunks = split_text(text, size=100, overlap=20)
    assert len(chunks) > 1
    tail = chunks[0].split()[-20:]
    assert chunks[1].split()[:20] == tail


def test_no_words_lost():
    text = " ".join(f"Sentence {i} ends here." for i in range(100))
    chunks = split_text(text, size=30, overlap=5)
    joined = " ".join(chunks)
    for i in range(100):
        assert f"Sentence {i} ends here." in joined


def test_bad_overlap_rejected():
    with pytest.raises(ValueError):
        split_text("hello", size=10, overlap=10)
