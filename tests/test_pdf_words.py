"""Native text comes out as whole words, whatever the PDF does with fonts."""
import ingest.pdf.render as render
from ingest.pdf.types import SOFT_HYPHEN


class _FakePage:
    def __init__(self, chars):
        self._chars = chars

    def get_textpage(self):
        return self

    def get_height(self):
        return 100

    def count_chars(self):
        return len(self._chars)

    def get_charbox(self, i):
        return self._chars[i][1]

    def close(self):
        pass


def _words(monkeypatch, chars):
    page = _FakePage(chars)
    monkeypatch.setattr(render.pdfium_c, "FPDFText_GetUnicode",
                        lambda tp, i: ord(tp._chars[i][0]))
    return render._native_text(page, 1.0, 0)


def _line(text, bottom=10.0, top=20.0):
    return [(c, (i * 5.0, bottom, i * 5.0 + 4, top)) for i, c in enumerate(text)]


def test_words_split_on_spaces_with_top_left_boxes(monkeypatch):
    a, b = _words(monkeypatch, _line("RESEARCH ARTICLE"))
    assert (a.text, b.text) == ("RESEARCH", "ARTICLE")
    assert a.bbox == (0, 80, 39, 90)


def test_a_line_break_hyphen_is_marked_so_the_word_can_be_rejoined(monkeypatch):
    out = _words(monkeypatch, _line("labora\ufffetories"))
    assert [w.text for w in out] == ["labora" + SOFT_HYPHEN, "tories"]


def test_a_raised_power_of_ten_keeps_its_meaning(monkeypatch):
    raised = [("1", (10, 17, 12, 23)), ("3", (13, 17, 15, 23))]
    assert _words(monkeypatch, _line("10") + raised)[0].text == "10^13"


def test_ordinary_numbers_and_citation_marks_get_no_caret(monkeypatch):
    assert _words(monkeypatch, _line("1013"))[0].text == "1013"
    raised = [("1", (30, 17, 32, 23))]
    assert _words(monkeypatch, _line("cells") + raised)[0].text == "cells1"
