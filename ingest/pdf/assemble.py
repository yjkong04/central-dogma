"""Fuse per-page text blocks + layout regions into a ParsedPaper.

Pure: no I/O, no models. Cropping uses the in-memory page image. Regions are
read column by column (see `_reading_order`).
"""
from __future__ import annotations

import io
import re

from PIL import Image

from ingest.pmc import Figure, ParsedPaper, Section

from .types import SOFT_HYPHEN, FigureUnderstander, Page, Region, TextBlock

_LABEL_RE = re.compile(r"(figure|fig|table)\s*\.?\s*(\d+)", re.IGNORECASE)


# How a caption opens: "Fig 4. ...", "Table 1: ...". The punctuation keeps out
# sentences such as "Figure 2 shows ...".
_CAPTION_START_RE = re.compile(r"(figure|fig|table)\s*\.?\s*S?\d+\s*[.:|]", re.IGNORECASE)
# How a caption may open once the detector has called it one.
_LABEL_START_RE = re.compile(r"((extended data|supplementa(ry|l)|suppl?\.?|online)\s+)?"
                             r"(figure|fig|table|scheme|chart|box)\s*\.?\s*S?\d+", re.IGNORECASE)
_BARE_LINK_RE = re.compile(r"(https?://)?(dx\.)?doi(\.org)?[:/]*\s*10\.\d+/\S+", re.IGNORECASE)

# A picture without a caption that covers less of the page than this is a logo
# or an icon, not a figure.
_MIN_UNCAPTIONED_AREA = 0.02

# When the detector's box takes in the caption, its text runs on into the cells.
_MAX_INNER_CAPTION = 300


def _area(r: Region) -> float:
    x0, y0, x1, y1 = r.bbox
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def _drop_repeats(regions: list[Region]) -> list[Region]:
    """Merge regions that mostly sit inside a larger one of the same sort.

    The detector often reports one paragraph or figure twice. A caption inside
    a table's box is a different sort, so it stays.
    """
    def sort_of(r: Region) -> str:
        return {"table": "figure", "list": "text"}.get(r.kind, r.kind)

    kept: list[Region] = []
    for r in sorted(regions, key=_area, reverse=True):
        x0, y0, x1, y1 = r.bbox
        for i, k in enumerate(kept):
            kx0, ky0, kx1, ky1 = k.bbox
            overlap = (max(0.0, min(x1, kx1) - max(x0, kx0))
                       * max(0.0, min(y1, ky1) - max(y0, ky0)))
            if sort_of(k) == sort_of(r) and overlap > 0.7 * _area(r):
                if sort_of(r) != "figure":  # keep a line only the smaller box covers
                    kept[i] = Region(k.kind, (min(x0, kx0), min(y0, ky0), max(x1, kx1),
                                              max(y1, ky1)), k.page, k.score)
                break
        else:
            kept.append(r)
    return kept


def _assign_blocks(regions: list[Region], blocks: list[TextBlock]) -> dict[int, list[TextBlock]]:
    """Give each block to the smallest region around its center, so that text
    where two regions overlap is read once. Keyed by id(region)."""
    out: dict[int, list[TextBlock]] = {id(r): [] for r in regions}
    by_area = sorted(regions, key=_area)
    for b in blocks:
        cx, cy = (b.bbox[0] + b.bbox[2]) / 2, (b.bbox[1] + b.bbox[3]) / 2
        for r in by_area:
            x0, y0, x1, y1 = r.bbox
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                out[id(r)].append(b)
                break
    return out


def _split_after_ligature(a: TextBlock, b: TextBlock) -> bool:
    """Some PDFs store a space after the fi and fl ligatures: "signifi cance".

    It is drawn much narrower than a real one, which tells it from "90 fl in".
    """
    gap = b.bbox[0] - a.bbox[2]
    return (a.text.endswith(("fi", "fl")) and b.text[:1].islower()
            and abs(gap) < 0.22 * (a.bbox[3] - a.bbox[1])
            and b.bbox[1] < a.bbox[3] and a.bbox[1] < b.bbox[3])


def join_blocks(blocks: list[TextBlock]) -> str:
    """Blocks as running text, with words broken across lines put back together."""
    text = ""
    for i, b in enumerate(blocks):
        if i and not _split_after_ligature(blocks[i - 1], b):
            text += " "
        text += b.text
    text = text.replace(SOFT_HYPHEN + " ", "").replace(SOFT_HYPHEN, "-")
    # A superscript before punctuation leaves a gap: "cm3 , and".
    return re.sub(r" +([,;:)]|\.(?!\d))", r"\1", text).strip()


def _split(regions: list[Region], axis: int, slack: float) -> list[list[Region]]:
    """Group regions wherever a clear gap crosses the page (axis 0: x, 1: y)."""
    groups: list[list[Region]] = []
    edge = 0.0
    for r in sorted(regions, key=lambda r: r.bbox[axis]):
        if groups and r.bbox[axis] < edge - slack:
            groups[-1].append(r)
        else:
            groups.append([r])
        edge = max(edge, r.bbox[axis + 2]) if len(groups[-1]) > 1 else r.bbox[axis + 2]
    return groups


def _reading_order(regions: list[Region], slack: float) -> list[Region]:
    """Left column to its end, then the next one.

    Anything that spans the columns (a title, a wide table) splits the page into
    bands, and each band is read on its own. `slack` forgives boxes that
    slightly overlap.
    """
    if len(regions) < 2:  # none on a blank page
        return list(regions)
    columns = _split(regions, 0, slack)
    if len(columns) > 1:
        return [r for c in columns for r in _reading_order(c, slack)]
    rows = _split(regions, 1, slack)
    if len(rows) == 1:
        return sorted(regions, key=lambda r: (r.bbox[1], r.bbox[0]))
    # Rejoin neighbouring rows that are really paragraphs side by side in
    # columns, so a gap that happens to line up doesn't cut the columns.
    bands = [rows[0]]
    for row in rows[1:]:
        if len(_split(bands[-1] + row, 0, slack)) > 1:
            bands[-1] = bands[-1] + row
        else:
            bands.append(row)
    if len(bands) == 1:
        return sorted(regions, key=lambda r: (r.bbox[1], r.bbox[0]))
    return [r for b in bands for r in _reading_order(b, slack)]


def guess_title(regions: list[Region], blocks: list[TextBlock]) -> str | None:
    """The first page's heading in the largest type."""
    assigned = _assign_blocks(regions, blocks)
    best, best_size = None, 0.0
    for r in regions:
        words = assigned[id(r)]
        if r.kind != "title" or not words:
            continue
        # Tall letters set the size: a word's box is only as tall as its letters.
        size = max(b.bbox[3] - b.bbox[1] for b in words)
        if size > best_size:
            best, best_size = join_blocks(words), size
    return best


def _vertical_gap(a: Region, b: Region) -> float:
    """Vertical gap between two regions; 0 if they overlap vertically."""
    ay0, ay1 = a.bbox[1], a.bbox[3]
    by0, by1 = b.bbox[1], b.bbox[3]
    if by0 >= ay1:
        return by0 - ay1
    if by1 <= ay0:
        return ay0 - by1
    return 0.0


def _mark_captions(regions: list[Region], text: dict[int, str]) -> list[Region]:
    """Sort out what is really a caption, judging by how its text opens.

    The detector often calls a caption plain text or a heading. Updates `text`
    with the replaced regions.
    """
    out = []
    for r in regions:
        if r.kind in ("text", "title", "list") and _CAPTION_START_RE.match(text[id(r)]):
            new = Region("caption", r.bbox, r.page, r.score)
            text[id(new)] = text[id(r)]
            r = new
        out.append(r)
    return out


def _loose_caption(regions: list[Region], assigned: dict[int, list[TextBlock]],
                   blocks: list[TextBlock], page: int) -> tuple[Region, str] | None:
    """A caption the detector missed: words in no region that open like one."""
    taken = {id(b) for bs in assigned.values() for b in bs}
    loose = [b for b in blocks if id(b) not in taken]
    for i in range(len(loose)):
        if not _CAPTION_START_RE.match(join_blocks(loose[i:i + 4])):
            continue
        run = [loose[i]]
        for b in loose[i + 1:]:
            line = run[-1].bbox[3] - run[-1].bbox[1]
            if abs(b.bbox[1] - run[-1].bbox[1]) > 3 * line:
                break
            run.append(b)
        bbox = (min(b.bbox[0] for b in run), min(b.bbox[1] for b in run),
                max(b.bbox[2] for b in run), max(b.bbox[3] for b in run))
        return Region("caption", bbox, page), join_blocks(run)
    return None


def _match_captions(ordered: list[Region], text: dict[int, str],
                    page: Page) -> dict[int, Region]:
    """Which caption belongs to which figure or table, keyed by id(figure)."""
    figures = [r for r in ordered if r.kind in ("figure", "table")]
    captions = [r for r in ordered if r.kind == "caption"]
    out: dict[int, Region] = {}
    claimed: set[int] = set()
    # Captions sit above or below, in the same column. The closest pairs go
    # first, and one that opens with a label beats a legend or a credit.
    pairs = []
    for fig in figures:
        for cap in captions:
            gap = _vertical_gap(fig, cap)
            if (gap <= page.image.height * 0.15
                    and min(fig.bbox[2], cap.bbox[2]) > max(fig.bbox[0], cap.bbox[0])):
                pairs.append((not _LABEL_START_RE.match(text[id(cap)]), gap, fig, cap))
    for _, _, fig, cap in sorted(pairs, key=lambda p: p[:2]):
        if id(fig) not in out and id(cap) not in claimed:
            out[id(fig)] = cap
            claimed.add(id(cap))
    # Some captions sit beside their figure. Only what is left over is matched
    # this way, so a figure can't take the caption of one in the next column.
    min_area = _MIN_UNCAPTIONED_AREA * page.image.width * page.image.height
    for fig in figures:
        if id(fig) in out or _area(fig) < min_area:
            continue
        beside = [r for r in captions if id(r) not in claimed
                  and _vertical_gap(fig, r) == 0]
        if beside:
            cap = min(beside, key=lambda r: max(r.bbox[0] - fig.bbox[2], fig.bbox[0] - r.bbox[2]))
            out[id(fig)] = cap
            claimed.add(id(cap))
    return out


def _crop_png(image: Image.Image, bbox: Region) -> bytes:
    x0, y0, x1, y1 = (int(v) for v in bbox.bbox)
    x0, y0 = max(0, x0), max(0, y0)
    crop = image.crop((x0, y0, min(x1, image.width), min(y1, image.height)))
    buf = io.BytesIO()
    crop.save(buf, format="PNG")
    return buf.getvalue()


def _label_from(caption: str) -> str | None:
    m = _LABEL_RE.search(caption or "")
    if not m:
        return None
    kind = "Table" if m.group(1).lower() == "table" else "Figure"
    return f"{kind} {m.group(2)}"


def assemble(paper_id: str, title: str | None, pages: list[Page],
             text_by_page: dict[int, list[TextBlock]],
             regions_by_page: dict[int, list[Region]],
             understander: FigureUnderstander) -> ParsedPaper:
    sections: list[Section] = []
    figures: list[Figure] = []
    current: Section | None = None

    for page in sorted(pages, key=lambda p: p.index):
        blocks = text_by_page.get(page.index, [])
        # A box thinner than a pixel can't be cropped.
        regions = _drop_repeats([r for r in regions_by_page.get(page.index, [])
                                 if min(r.bbox[2] - r.bbox[0], r.bbox[3] - r.bbox[1]) >= 1])
        assigned = _assign_blocks(regions, blocks)
        text = {id(r): join_blocks(assigned[id(r)]) for r in regions}
        regions = _mark_captions(
            [r for r in regions if r.kind != "margin"
             and not _BARE_LINK_RE.fullmatch(text[id(r)])], text)
        loose = _loose_caption(regions, assigned, blocks, page.index)
        if loose is not None:
            regions.append(loose[0])
            text[id(loose[0])] = loose[1]
        page_area = page.image.width * page.image.height
        ordered = _reading_order(regions, slack=page.image.width * 0.01)
        captions = _match_captions(ordered, text, page)
        claimed = {id(c) for c in captions.values()}
        for region in ordered:
            if region.kind in ("figure", "table"):
                cap_region = captions.get(id(region))
                raw_caption = ""
                if cap_region is not None:
                    raw_caption = text[id(cap_region)]
                elif _CAPTION_START_RE.match(text[id(region)]):
                    raw_caption = text[id(region)][:_MAX_INNER_CAPTION]
                elif _area(region) < _MIN_UNCAPTIONED_AREA * page_area:
                    continue
                crop = _crop_png(page.image, region)
                label = _label_from(raw_caption)
                caption = understander.describe(
                    Image.open(io.BytesIO(crop)), raw_caption) or raw_caption or "figure"
                figures.append(Figure(
                    label=label, caption=caption, image_bytes=crop))
            elif region.kind == "title":
                heading = text[id(region)]
                if not heading:
                    continue
                current = Section(title=heading, text="")
                sections.append(current)
            elif id(region) not in claimed:
                # Text, a list, or a caption with no figure on its page, as on a
                # preprint's "Figure legends" page.
                body = text[id(region)]
                if not body:
                    continue
                if current is None:
                    current = Section(title=None, text="")
                    sections.append(current)
                current.text = (current.text + " " + body).strip() if current.text else body

    sections = [s for s in sections if s.text or s.title]
    return ParsedPaper(paper_id=paper_id, title=title, sections=sections, figures=figures)
