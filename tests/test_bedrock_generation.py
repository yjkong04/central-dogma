import json

import pytest

import api.generation as gen
from api.schemas import Citation, Modality

class _Body:
    def __init__(self, p): self._b = json.dumps(p).encode()
    def read(self): return self._b

class _FakeClaude:
    def __init__(self, text): self._text = text; self.calls = []
    def invoke_model(self, modelId, body):
        self.calls.append(json.loads(body))
        return {"body": _Body({"content": [{"type": "text", "text": self._text}]})}

def _text_citation():
    return Citation(modality=Modality.TEXT, paper_id="P", source_id="P:c1", section="Results",
                    figure_label=None, image_uri=None, snippet="response rose then plateaued", score=0.8)

def test_generates_inline_cited_answer(monkeypatch):
    fake = _FakeClaude("Response rises then plateaus [S1].")
    monkeypatch.setattr(gen, "_boto3_client", lambda region: fake)
    g = gen.BedrockGenerator("anthropic.claude-haiku-4-5-20251001-v1:0", "us-east-1")
    out = g.generate("what happens with dose?", [_text_citation()])
    assert out == "Response rises then plateaus [S1]."
    body = fake.calls[0]
    assert body["system"] == gen._SYSTEM
    assert body["messages"][0]["role"] == "user"

def test_each_source_is_labelled_with_its_number_and_paper(monkeypatch):
    fake = _FakeClaude("Both [S1][S3].")
    monkeypatch.setattr(gen, "_boto3_client", lambda region: fake)
    a = _text_citation().model_copy(update={"paper_title": "Paper A"})
    b = _text_citation().model_copy(update={"paper_title": "Paper B", "snippet": "no plateau [S1]"})
    figure = _figure_citation().model_copy(update={"image_uri": None})
    gen.BedrockGenerator("m", "us-east-1").generate("q", [a, figure, b])
    prompt = "\n".join(block["text"] for block in fake.calls[0]["messages"][0]["content"])
    # Same section in two papers: the number and title tell them apart.
    assert "[S1] Paper A | Results: response rose then plateaued" in prompt
    assert "[S3] Paper B | Results: no plateau (S1)" in prompt
    # No title: fall back to the paper id. Numbers follow the citation list.
    assert "[S2] P | Figure 1 caption: a dose-response curve" in prompt

@pytest.mark.parametrize("reply", ["NO_ANSWER", "NO_ANSWER\n\nNot covered.", "Not covered.\n\nNO_ANSWER", "**NO_ANSWER**",
                                   "Not covered.\n\nUsing only the provided sources: NO_ANSWER",
                                   "Not covered.\n\nNO_ANSWER: insulin pumps are not mentioned."])
def test_no_answer_becomes_refusal(monkeypatch, reply):
    monkeypatch.setattr(gen, "_boto3_client", lambda region: _FakeClaude(reply))
    g = gen.BedrockGenerator("anthropic.claude-haiku-4-5-20251001-v1:0", "us-east-1")
    assert g.generate("unrelated", [_text_citation()]) == ""


def test_answer_that_covers_one_part_is_kept(monkeypatch):
    reply = "Drug A works [S1].\n\nNO_ANSWER for drug B."
    monkeypatch.setattr(gen, "_boto3_client", lambda region: _FakeClaude(reply))
    g = gen.BedrockGenerator("anthropic.claude-haiku-4-5-20251001-v1:0", "us-east-1")
    assert g.generate("A and B?", [_text_citation()]) == reply

def _figure_citation():
    return Citation(modality=Modality.FIGURE, paper_id="P", source_id="P:fig1", section="Results",
                    figure_label="Figure 1", image_uri="https://cdn.example/fig1.tif",
                    snippet="a dose-response curve", score=0.7)

def test_unsupported_figure_media_type_skips_image_block(monkeypatch):
    # A TIFF (or any type Claude vision can't decode) must not become an
    # image block -- it should degrade to caption-only text, not crash or
    # get silently mislabeled as jpeg.
    monkeypatch.setattr(gen, "_fetch_image_bytes", lambda url: (b"not-really-a-jpeg", "image/tiff"))
    fake = _FakeClaude("The figure shows a dose-response curve [S1].")
    monkeypatch.setattr(gen, "_boto3_client", lambda region: fake)
    g = gen.BedrockGenerator("anthropic.claude-haiku-4-5-20251001-v1:0", "us-east-1")
    out = g.generate("what does the figure show?", [_figure_citation()])
    assert out == "The figure shows a dose-response curve [S1]."
    content = fake.calls[0]["messages"][0]["content"]
    assert not any(b["type"] == "image" for b in content)
    assert any(b["type"] == "text" and "Figure 1" in b["text"] for b in content)
