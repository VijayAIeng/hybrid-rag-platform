from app.generation.text_utils import ThinkFilter, strip_think, to_multimodal


def run(pieces):
    f = ThinkFilter()
    return "".join(f.feed(p) for p in pieces) + f.flush()


def test_plain_answer_passes_through():
    assert run(["Hel", "lo ", "there"]) == "Hello there"


def test_think_block_removed_even_when_split():
    assert run(["<th", "ink>plan", " it</thi", "nk>\n\nAnswer."]) == "Answer."


def test_short_answer_is_not_lost():
    assert run(["<"]) == "<"


def test_strip_think_on_full_text():
    assert strip_think("<think>x</think>\n\nFinal") == "Final"


def test_messages_become_typed_parts():
    out = to_multimodal([{"role": "user", "content": "hi"}])
    assert out == [{"role": "user", "content": [{"type": "text", "text": "hi"}]}]
