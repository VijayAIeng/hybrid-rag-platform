import re

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def split_text(text: str, size: int = 180, overlap: int = 30) -> list[str]:
    """Pack whole sentences into chunks of ~`size` words.

    Sentences are never cut in the middle unless a single sentence is longer
    than `size`. Each new chunk starts with the last `overlap` words of the
    previous one so an answer that straddles a boundary is still retrievable.
    """
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")

    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return []

    units: list[list[str]] = []
    for para in re.split(r"\n\s*\n", text):
        for sentence in _SENTENCE_END.split(para.strip()):
            words = sentence.split()
            for i in range(0, len(words), size):
                units.append(words[i : i + size])

    chunks: list[str] = []
    current: list[str] = []
    fresh = 0  # words added since the last flush, excluding the overlap

    for unit in units:
        if current and fresh > 0 and len(current) + len(unit) > size:
            chunks.append(" ".join(current))
            current = current[-overlap:] if overlap else []
            fresh = 0
        current.extend(unit)
        fresh += len(unit)

    if fresh > 0:
        chunks.append(" ".join(current))
    return chunks
