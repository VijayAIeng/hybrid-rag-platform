import re

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.S)


def to_multimodal(messages: list[dict]) -> list[dict]:
    """Qwen3.5 is a vision-language model, so its chat template wants content
    as a list of typed parts even for plain text."""
    return [{"role": m["role"], "content": [{"type": "text", "text": m["content"]}]}
            for m in messages]


def strip_think(text: str) -> str:
    return _THINK_BLOCK.sub("", text).strip()


class ThinkFilter:
    """Drops a leading <think>...</think> block from a token stream.

    Thinking is switched off in the chat template, so normally nothing is
    filtered. This is a safety net in case the model emits it anyway.
    """

    _OPEN, _CLOSE = "<think>", "</think>"

    def __init__(self):
        self.buf = ""
        self.state = "start"  # start -> thinking -> answer

    def feed(self, piece: str) -> str:
        if self.state == "answer":
            return piece
        self.buf += piece

        if self.state == "start":
            head = self.buf.lstrip()
            if len(head) < len(self._OPEN) and self._OPEN.startswith(head):
                return ""  # could still turn into the opening tag
            if head.startswith(self._OPEN):
                self.state = "thinking"
                self.buf = head[len(self._OPEN):]
            else:
                self.state = "answer"
                out, self.buf = self.buf, ""
                return out

        if self.buf.count(self._CLOSE):
            self.state = "answer"
            out = self.buf.split(self._CLOSE, 1)[1].lstrip()
            self.buf = ""
            return out
        self.buf = self.buf[-len(self._CLOSE):]  # keep a tail in case the tag is split
        return ""

    def flush(self) -> str:
        if self.state == "start":
            out, self.buf = self.buf, ""
            return out
        return ""
