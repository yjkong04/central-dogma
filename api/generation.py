"""Answer generators.

Two implementations behind one interface:

- `ExtractiveGenerator` — deterministic, dependency-free. Stitches the top
  retrieved passage and figure caption into a grounded answer. The default, so
  the demo backend and tests need no model.
- `QwenVisionGenerator` — a local Hugging Face Qwen2.5-VL model that reasons over
  the retrieved text AND the actual figure images (fetched from each figure
  citation's `image_uri`). Heavy deps (torch/transformers), imported lazily and
  kept in requirements-ml.txt.

Both take the retrieved citations and return answer text that cites them as [S1],
[S2], ... in the order given; the pipeline resolves those markers (api/citing.py).
When a generator can't ground an answer it returns the empty string, and the pipeline
turns that into a refusal.
"""

from __future__ import annotations

import base64
import io
import json
import re
import urllib.error
import urllib.request
from typing import Protocol

from .citing import SOURCE_MARKER, without_markers
from .planning import (
    FOLLOW_UP_PROMPT, SEARCH_AGAIN, SPLIT_PROMPT, follow_up_request, read_follow_up, read_parts,
)
from .schemas import Citation, Modality, Previous

_USER_AGENT = "central-dogma/0.1"

_SYSTEM = (
    "You are a scientific literature assistant. Answer the question using ONLY the "
    "provided sources: text passages and figure images with their captions. The sources "
    "come from different papers, and each is labelled with a number, its paper's title "
    "and its place in that paper.\n"
    "- After each claim, cite the sources that support it by number, like [S1] or "
    "[S2][S5]. Use only these labels; ignore reference numbers inside the passages.\n"
    "- Use whichever sources help and ignore the rest. One paper may be enough.\n"
    "- Do not assume the papers are comparable. If they studied different patients, "
    "methods or measures, say so instead of merging or ranking their results.\n"
    "- If you connect papers to reach a conclusion that none of them states, say that it "
    "is your inference and cite the sources behind it.\n"
    "- If the sources answer only part of the question, answer that part and say what "
    "they do not cover.\n"
    "- Write short plain paragraphs. Do not use headings, bold or other Markdown.\n"
    "- If the question compares things that can't be compared from these sources, still "
    "answer: say why, and what each paper found.\n"
    "Do not use outside knowledge. If the sources do not cover anything the question asks "
    "about, reply with exactly: NO_ANSWER."
)


class Generator(Protocol):
    """Writes the answer. One that can also plan searches has `split` and `follow_up`
    methods, and its `generate` takes `may_search` (see api/planning.py and BedrockGenerator)."""

    def generate(self, question: str, citations: list[Citation]) -> str: ...


_MAX_ANSWER_TOKENS = 1024
_MAX_SPLIT_TOKENS = 200
_MAX_FOLLOW_UP_TOKENS = 1024  # room for a long question written out in full

# At the start or end of the reply, or on a line of its own.
_NO_ANSWER = re.compile(
    r"\A\W*NO_ANSWER\b|\bNO_ANSWER\W*\Z|^\W*NO_ANSWER\W*$", re.IGNORECASE | re.MULTILINE
)


def _or_refusal(answer: str) -> str:
    """Empty when the model refused, even if it explains itself around the marker.

    A marker inside an answer that cites sources is about one part of the question, so
    that answer is kept.
    """
    if _NO_ANSWER.search(answer):
        return ""
    return "" if "NO_ANSWER" in answer and not SOURCE_MARKER.search(answer) else answer


# Each citation with the number it is cited by.
Numbered = tuple[int, Citation]


def _split(citations: list[Citation]) -> tuple[list[Numbered], list[Numbered]]:
    numbered = list(enumerate(citations, start=1))
    text = [(n, c) for n, c in numbered if c.modality == Modality.TEXT]
    figures = [(n, c) for n, c in numbered if c.modality == Modality.FIGURE]
    return text, figures


def _source_text(n: int, c: Citation) -> str:
    """One source as the model reads it: number, paper, place, then the text."""
    paper = c.paper_title or c.paper_id
    if c.modality == Modality.FIGURE:
        source = f"{paper} | {c.figure_label or 'Figure'} caption: {c.snippet}"
    else:
        source = f"{paper} | {c.section or 'Passage'}: {c.snippet}"
    return f"[S{n}] {without_markers(source)}"


class ExtractiveGenerator:
    """Deterministic, no-model answer used by the demo backend and tests."""

    def generate(self, question: str, citations: list[Citation]) -> str:
        text, figures = _split(citations)
        parts: list[str] = []
        if text:
            n, passage = text[0]
            parts.append(f"{without_markers(passage.snippet)} [S{n}]")
        if figures:
            n, f = figures[0]
            quote = f"{f.figure_label or 'The figure'} supports this: {f.snippet}"
            parts.append(f"{without_markers(quote)} [S{n}]")
        return " ".join(parts)


def _fetch_image(url: str):
    """Fetch a figure image URL and return a PIL RGB image."""
    from PIL import Image  # lazy: only the vision path needs Pillow

    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    return Image.open(io.BytesIO(data)).convert("RGB")


def _boto3_client(region: str):
    import boto3  # lazy

    return boto3.client("bedrock-runtime", region_name=region)


_IMG_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
              "gif": "image/gif", "webp": "image/webp"}


def _fetch_image_bytes(url: str) -> tuple[bytes, str]:
    """Fetch a figure image as raw bytes + media type. No PIL (torch-free path).

    Returns the actual detected media type -- from Content-Type if it names a
    supported image type, else from the URL extension, else an empty string
    for an unsupported/undetectable type (e.g. TIFF). Callers must not assume
    the media type is one Claude vision can decode; see `_SUPPORTED_MEDIA`.
    """
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read()
        ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip()
    media = ctype if ctype in _IMG_TYPES.values() else _IMG_TYPES.get(url.rsplit(".", 1)[-1].lower(), "")
    return data, media


# Media types Claude's vision API can decode (Bedrock InvokeModel image blocks).
_SUPPORTED_MEDIA = {"image/jpeg", "image/png", "image/gif", "image/webp"}


class QwenVisionGenerator:
    """Local Qwen2.5-VL that reasons over retrieved text + figure images."""

    def __init__(self, model_name: str = "Qwen/Qwen2.5-VL-3B-Instruct") -> None:
        # Lazy so the base image / demo backend never import torch/transformers.
        from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

        # On managed networks, route TLS through the OS trust store for the CDN fetch.
        try:
            import truststore

            truststore.inject_into_ssl()
        except Exception:
            pass

        self._model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            model_name, torch_dtype="auto", device_map="auto"
        )
        self._processor = AutoProcessor.from_pretrained(model_name)

    def _build_messages(self, question: str, citations: list[Citation]) -> tuple[list, list]:
        text, figures = _split(citations)
        content: list[dict] = []
        if text:
            passages = "\n\n".join(_source_text(n, c) for n, c in text)
            content.append({"type": "text", "text": "Text sources:\n" + passages})

        images = []
        for n, c in figures:
            if c.image_uri:
                try:
                    img = _fetch_image(c.image_uri)
                except Exception:
                    continue  # unreachable image: fall back to its caption text only
                images.append(img)
                content.append({"type": "text", "text": _source_text(n, c)})
                content.append({"type": "image", "image": img})
            else:
                content.append({"type": "text", "text": _source_text(n, c)})

        content.append({"type": "text", "text": f"Question: {question}"})
        messages = [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": content},
        ]
        return messages, images

    def generate(self, question: str, citations: list[Citation]) -> str:
        messages, images = self._build_messages(question, citations)
        prompt = self._processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self._processor(
            text=[prompt], images=images or None, padding=True, return_tensors="pt"
        ).to(self._model.device)
        generated = self._model.generate(**inputs, max_new_tokens=_MAX_ANSWER_TOKENS)
        trimmed = generated[:, inputs.input_ids.shape[1] :]
        answer = self._processor.batch_decode(
            trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
        )[0].strip()
        # The model emits NO_ANSWER when the sources don't support one -> refuse.
        return _or_refusal(answer)


class HostedGenerator:
    """A hosted model that can plan searches as well as answer.

    Reasons over retrieved passages + figure images, emits inline [S1] citations, and
    returns '' on NO_ANSWER (refusal). A subclass only says how to call its model.
    """

    _max_tokens = _MAX_ANSWER_TOKENS

    def _reply(self, system: str, content: list[dict], max_tokens: int) -> str:
        """The model's text for one turn. `content` holds Anthropic-style blocks."""
        raise NotImplementedError

    def _content(self, question: str, citations: list[Citation]) -> list[dict]:
        text, figures = _split(citations)
        blocks: list[dict] = []
        if text:
            passages = "\n\n".join(_source_text(n, c) for n, c in text)
            blocks.append({"type": "text", "text": "Text sources:\n" + passages})
        for n, c in figures:
            blocks.append({"type": "text", "text": _source_text(n, c)})
            if c.image_uri:
                try:
                    img, media = _fetch_image_bytes(c.image_uri)
                    if media in _SUPPORTED_MEDIA:
                        blocks.append({"type": "image", "source": {
                            "type": "base64", "media_type": media,
                            "data": base64.b64encode(img).decode(),
                        }})
                    # else: unsupported/undetectable type (e.g. TIFF) -- skip
                    # the image block, caption text already added above.
                except Exception:
                    pass  # unreachable image: caption text already added
        blocks.append({"type": "text", "text": f"Question: {question}"})
        return blocks

    def follow_up(self, question: str, previous: Previous) -> str | None:
        """A follow-up written out as a full question, or None if it stands on its own."""
        text = follow_up_request(question, previous.question, previous.answer)
        content = [{"type": "text", "text": text}]
        return read_follow_up(self._reply(FOLLOW_UP_PROMPT, content, _MAX_FOLLOW_UP_TOKENS))

    def split(self, question: str) -> list[str]:
        """The parts of a question that asks about several things, else []."""
        content = [{"type": "text", "text": f"Question: {question}"}]
        return read_parts(self._reply(SPLIT_PROMPT, content, _MAX_SPLIT_TOKENS))

    def generate(self, question: str, citations: list[Citation], may_search: bool = False) -> str:
        """Answer. With `may_search`, the answer may ask for another search (read_searches)."""
        system = _SYSTEM + SEARCH_AGAIN if may_search else _SYSTEM
        answer = self._reply(system, self._content(question, citations), self._max_tokens)
        return _or_refusal(answer)


class BedrockGenerator(HostedGenerator):
    """Amazon Bedrock Claude (vision). Auth via the Lambda IAM role (no key)."""

    def __init__(self, model_id: str, region: str, max_tokens: int = _MAX_ANSWER_TOKENS) -> None:
        self._model_id = model_id
        self._max_tokens = max_tokens
        self._client = _boto3_client(region)

    def _reply(self, system: str, content: list[dict], max_tokens: int) -> str:
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": content}],
        }
        resp = self._client.invoke_model(modelId=self._model_id, body=json.dumps(body))
        payload = json.loads(resp["body"].read())
        return "".join(b.get("text", "") for b in payload.get("content", [])).strip()


class GeneratorBusy(Exception):
    """The model's quota is used up for now."""


class GeneratorUnavailable(Exception):
    """The model couldn't be reached, or failed."""


_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiGenerator(HostedGenerator):
    """Google Gemini, for the free deployment (deploy/vercel.md).

    On a key without billing, Google refuses calls over the free quota instead of
    charging for them, and may use what it is sent to improve its products.
    """

    def __init__(self, model_id: str, api_key: str) -> None:
        if not api_key:
            raise ValueError("generator=gemini needs CENTRALDOGMA_GEMINI_API_KEY")
        self._url = _GEMINI_URL.format(model=model_id)
        self._key = api_key

    def _reply(self, system: str, content: list[dict], max_tokens: int) -> str:
        parts = [
            {"text": block["text"]} if block["type"] == "text" else
            {"inlineData": {"mimeType": block["source"]["media_type"], "data": block["source"]["data"]}}
            for block in content
        ]
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
            # Thinking counts towards the output limit, so keep it to the minimum.
            "generationConfig": {"maxOutputTokens": max_tokens,
                                 "thinkingConfig": {"thinkingLevel": "minimal"}},
        }
        # The key goes in a header: a URL can end up in logs and error messages.
        req = urllib.request.Request(self._url, data=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "x-goog-api-key": self._key,
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read())
        except urllib.error.HTTPError as err:
            if err.code == 429:
                raise GeneratorBusy from err
            raise GeneratorUnavailable(f"Gemini answered {err.code}") from err
        except OSError as err:  # no connection, or no reply in time
            raise GeneratorUnavailable("Gemini could not be reached") from err
        # No candidates, or one without content, means Gemini declined to reply.
        candidate = (payload.get("candidates") or [{}])[0]
        found = candidate.get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in found if not p.get("thought")).strip()


def build_generator(kind: str, model_name: str) -> Generator:
    if kind == "extractive":
        return ExtractiveGenerator()
    if kind == "qwen-vision":
        return QwenVisionGenerator(model_name=model_name)
    if kind == "bedrock":
        from .config import get_settings
        return BedrockGenerator(model_name, get_settings().aws_region)
    if kind == "gemini":
        from .config import get_settings
        return GeminiGenerator(model_name, get_settings().gemini_api_key)
    raise ValueError(f"unknown generator kind: {kind!r}")
