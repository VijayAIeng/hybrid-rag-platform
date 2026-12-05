from pathlib import Path

SUPPORTED = {".pdf", ".txt", ".md", ".docx"}


def load_file(path: Path) -> list[tuple[str, dict]]:
    """Returns a list of (text, metadata). PDFs give one entry per page so
    we can cite page numbers later."""
    ext = path.suffix.lower()

    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        return [
            (page.extract_text() or "", {"page": i + 1})
            for i, page in enumerate(reader.pages)
        ]

    if ext == ".docx":
        import docx

        doc = docx.Document(str(path))
        text = "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
        return [(text, {})]

    if ext in (".txt", ".md"):
        return [(path.read_text(encoding="utf-8", errors="ignore"), {})]

    raise ValueError(f"unsupported file type: {ext}")
