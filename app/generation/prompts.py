from app.models import Hit

SYSTEM = (
    "You answer questions using only the numbered context passages provided. "
    "Cite the passages you used like [1] or [2]. "
    "If the context does not contain the answer, say you could not find it in "
    "the documents. Do not guess."
)

CONDENSE = (
    "Rewrite the user's last message as a single standalone search query, "
    "using the conversation for any missing context. "
    "Return only the query."
)


def format_context(hits: list[Hit]) -> str:
    parts = []
    for i, h in enumerate(hits, 1):
        page = f", page {h.page}" if h.page else ""
        parts.append(f"[{i}] ({h.source}{page})\n{h.text}")
    return "\n\n".join(parts)


def build_messages(question: str, hits: list[Hit], history: list[dict]) -> list[dict]:
    context = format_context(hits) if hits else "(no relevant passages found)"
    msgs = [{"role": "system", "content": SYSTEM}]
    msgs += history
    msgs.append({"role": "user",
                 "content": f"Context:\n{context}\n\nQuestion: {question}"})
    return msgs


def condense_messages(question: str, history: list[dict]) -> list[dict]:
    convo = "\n".join(f"{m['role']}: {m['content']}" for m in history)
    return [
        {"role": "system", "content": CONDENSE},
        {"role": "user", "content": f"{convo}\nuser: {question}"},
    ]
