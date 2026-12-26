"""Rasterize PDF pages and extract the native text layer (if any).

pypdfium2 is a lightweight, CPU-only binding fast enough to run in CI, so
rendering is not gated behind the slow marker.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image

from .types import SOFT_HYPHEN, Page, PdfIngestError, TextBlock

logger = logging.getLogger(__name__)

# Untrusted PDFs can declare huge page dimensions; without a cap a single
# page can try to allocate an enormous bitmap (OOM / DoS). ~40 MP is well
# above any normal document page at typical ingestion DPI.
MAX_RENDER_PX = 40_000_000  # ~40 MP cap per rendered page

# pdfium's stand-ins for a hyphen that only breaks a word across lines.
_LINE_BREAK_HYPHENS = {0x02, 0xAD, 0xFFFE}
_EXPONENT_CHARS = set("0123456789-+\u2212\u2013")


class RenderError(PdfIngestError):
    """Base class for page-render failures."""


class RenderTooLarge(RenderError):
    """Raised when a page's rendered bitmap would exceed MAX_RENDER_PX."""


def render_pdf(path: str | Path, dpi: int = 200, max_pages: int = 40) -> list[Page]:
    p = Path(path)
    if not p.exists():
        raise PdfIngestError(f"PDF not found: {p}")
    scale = dpi / 72.0
    try:
        doc = pdfium.PdfDocument(str(p))
    except Exception as e:  # pypdfium raises assorted errors on bad input
        raise PdfIngestError(f"cannot open PDF {p}: {e}") from e
    pages: list[Page] = []
    try:
        for i in range(min(len(doc), max_pages)):
            try:
                page = doc[i]
                image = _rasterize_page(page, i, dpi)
            except Exception as e:  # untrusted page: isolate, don't abort the whole PDF
                logger.warning("skipping page %d of %s: %s", i, p, e)
                continue
            try:
                native = _native_text(page, scale, i)
            except Exception as e:  # text extraction bug: keep the rendered image, drop text
                logger.warning(
                    "native text extraction failed for page %d of %s: %s", i, p, e
                )
                native = []
            pages.append(Page(index=i, image=image, native_text=native))
    finally:
        doc.close()
    return pages


def _guard_render_size(width_px: int, height_px: int) -> None:
    """Raise RenderTooLarge if the requested bitmap would exceed MAX_RENDER_PX."""
    if width_px * height_px > MAX_RENDER_PX:
        raise RenderTooLarge(
            f"render size {width_px}x{height_px} exceeds cap {MAX_RENDER_PX}"
        )


def _rasterize_page(page: "pdfium.PdfPage", index: int, dpi: int) -> Image.Image:
    """Render a single page to a PIL image, bounded by MAX_RENDER_PX."""
    scale = dpi / 72.0
    width_pt, height_pt = page.get_size()
    _guard_render_size(int(width_pt * scale), int(height_pt * scale))
    return page.render(scale=scale).to_pil().convert("RGB")


def _native_text(page: "pdfium.PdfPage", scale: float, page_index: int) -> list[TextBlock]:
    """Words from the embedded text layer; [] if none.

    Built from characters, not pdfium's text rects: a rect ends wherever the
    font or kerning changes, which cuts words apart ("RESEA RCH").
    """
    tp = page.get_textpage()
    height = page.get_height()
    blocks: list[TextBlock] = []
    chars: list[tuple[str, tuple[float, float, float, float]]] = []

    def flush(suffix: str = "") -> None:
        if not chars:
            return
        x0, y0 = min(b[0] for _, b in chars), min(b[1] for _, b in chars)
        x1, y1 = max(b[2] for _, b in chars), max(b[3] for _, b in chars)
        # to top-left pixel space
        bbox = (x0 * scale, (height - y1) * scale, x1 * scale, (height - y0) * scale)
        blocks.append(TextBlock(text=_word_text(chars) + suffix, bbox=bbox, page=page_index))
        chars.clear()

    try:
        for i in range(tp.count_chars()):
            code = pdfium_c.FPDFText_GetUnicode(tp, i)
            if code in _LINE_BREAK_HYPHENS:
                flush(SOFT_HYPHEN)
            elif code < 0x20 or chr(code).isspace():
                flush()
            elif not 0xD800 <= code <= 0xDFFF:
                chars.append((chr(code), tp.get_charbox(i)))
        flush()
    except pdfium.PdfiumError:
        # No usable text layer on this page: fall back to OCR upstream.
        return []
    finally:
        tp.close()
    return blocks


def _word_text(chars) -> str:
    """Join a word's characters, writing a raised power of ten as 10^13.

    Without the caret it reads as 1013, a different number.
    """
    out = ""
    base = None  # box of the zero in "10" while its exponent is being read
    for ch, box in chars:
        raised = base is not None and box[3] > base[3] and (
            (box[1] + box[3]) / 2 > base[1] + 0.6 * (base[3] - base[1]))
        if raised and ch in _EXPONENT_CHARS:
            if out.endswith("10") and not out.endswith("^10"):
                out += "^"
        else:
            base = box if ch == "0" and re.search(r"(?<!\d)1$", out) else None
        out += ch
    return out
