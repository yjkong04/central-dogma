import pytest
from PIL import Image

from ingest.pdf.assemble import assemble, guess_title, join_blocks
from ingest.pdf.caption import CaptionTextUnderstander
from ingest.pdf.types import SOFT_HYPHEN, Page, Region, TextBlock


def _page(w=100, h=100):
    return Page(index=0, image=Image.new("RGB", (w, h), "white"))


def _tb(text, y0, y1, page=0):
    return TextBlock(text=text, bbox=(0, y0, 100, y1), page=page)


def test_sections_group_text_under_titles_in_reading_order():
    pages = [_page()]
    text = [_tb("Introduction", 0, 10), _tb("We study X.", 10, 20),
            _tb("Methods", 40, 50), _tb("We did Y.", 50, 60)]
    regions = [Region("title", (0, 0, 100, 10), 0), Region("text", (0, 10, 100, 20), 0),
               Region("title", (0, 40, 100, 50), 0), Region("text", (0, 50, 100, 60), 0)]
    paper = assemble("pdf-abc", "My Paper", pages, {0: text}, {0: regions},
                     CaptionTextUnderstander())
    assert paper.paper_id == "pdf-abc" and paper.title == "My Paper"
    titles = [s.title for s in paper.sections]
    assert titles == ["Introduction", "Methods"]
    assert "We study X." in paper.sections[0].text
    assert "We did Y." in paper.sections[1].text


def test_figure_region_produces_a_figure_with_crop_and_nearest_caption():
    pages = [_page()]
    regions = [Region("figure", (10, 10, 60, 60), 0),
               Region("caption", (10, 62, 60, 70), 0)]
    text = [_tb("Figure 1. A scatter plot.", 62, 70)]
    paper = assemble("pdf-abc", None, pages, {0: text}, {0: regions},
                     CaptionTextUnderstander())
    assert len(paper.figures) == 1
    fig = paper.figures[0]
    assert fig.caption == "Figure 1. A scatter plot."
    assert fig.label == "Figure 1"
    assert isinstance(fig.image_bytes, bytes) and len(fig.image_bytes) > 0


def test_caption_less_figure_still_embeddable():
    pages = [_page()]
    regions = [Region("figure", (10, 10, 60, 60), 0)]
    paper = assemble("pdf-abc", None, pages, {0: []}, {0: regions},
                     CaptionTextUnderstander())
    assert len(paper.figures) == 1
    assert paper.figures[0].caption  # non-empty fallback ("figure")


def test_two_figures_get_distinct_nearest_captions_above_and_below():
    # Page tall enough that the 0.15*height threshold (45) is generous but the
    # cross-distances (30) are still inside it -- so correctness depends on
    # picking the *nearest* unclaimed caption, not just "any caption in range".
    pages = [_page(w=100, h=300)]
    regions = [
        Region("figure", (0, 10, 100, 60), 0),
        Region("caption", (0, 62, 100, 70), 0),   # belongs to the figure (below)
        Region("caption", (0, 90, 100, 98), 0),   # belongs to the table (above)
        Region("table", (0, 100, 100, 150), 0),
    ]
    text = [
        _tb("Figure 1. Plot A.", 62, 70),
        _tb("Table 1. Stats.", 90, 98),
    ]
    paper = assemble("pdf-abc", None, pages, {0: text}, {0: regions},
                     CaptionTextUnderstander())
    assert len(paper.figures) == 2
    fig, table = paper.figures
    assert fig.caption == "Figure 1. Plot A." and fig.label == "Figure 1"
    assert table.caption == "Table 1. Stats." and table.label == "Table 1"


def test_leading_text_before_any_title_gets_untitled_section():
    pages = [_page()]
    regions = [Region("text", (0, 0, 100, 10), 0),
               Region("title", (0, 20, 100, 30), 0),
               Region("text", (0, 30, 100, 40), 0)]
    text = [_tb("Leading para.", 0, 10), _tb("Heading", 20, 30), _tb("Body.", 30, 40)]
    paper = assemble("pdf-abc", None, pages, {0: text}, {0: regions},
                     CaptionTextUnderstander())
    assert paper.sections[0].title is None
    assert "Leading para." in paper.sections[0].text
    assert paper.sections[1].title == "Heading"
    assert "Body." in paper.sections[1].text


def _at(text, x0, y0, x1, y1):
    return TextBlock(text=text, bbox=(x0, y0, x1, y1), page=0)


def _assemble(regions, text, w=1000, h=1000):
    return assemble("pdf-abc", None, [_page(w, h)], {0: text}, {0: regions},
                    CaptionTextUnderstander())


def test_columns_are_read_one_after_the_other():
    # Heading across the page, two columns, then a table across both.
    boxes = [("title", "Methods", 0, 0, 1000, 50),
             ("text", "one", 0, 60, 480, 300), ("text", "three", 520, 60, 1000, 200),
             ("text", "two", 0, 310, 480, 500), ("text", "four", 520, 210, 1000, 500),
             ("text", "five", 0, 520, 1000, 600)]
    paper = _assemble([Region(k, tuple(b), 0) for k, _, *b in boxes],
                      [_at(t, *b) for _, t, *b in boxes])
    assert paper.sections[0].text == "one two three four five"


def test_text_reported_twice_is_kept_once():
    regions = [Region("text", (0, 0, 500, 100), 0), Region("text", (0, 5, 490, 100), 0)]
    paper = _assemble(regions, [_at("Only once.", 0, 40, 200, 60)])
    assert paper.sections[0].text == "Only once."


def test_running_heads_and_bare_links_are_left_out():
    regions = [Region("margin", (0, 0, 1000, 20), 0), Region("text", (0, 50, 1000, 100), 0),
               Region("text", (0, 120, 1000, 140), 0)]
    paper = _assemble(regions, [_at("Journal 0696", 0, 0, 300, 20), _at("Body.", 0, 60, 300, 80),
                                _at("doi:10.1371/journal.pbio.1.g002", 0, 120, 300, 140)])
    assert [s.text for s in paper.sections] == ["Body."]


def test_caption_labelled_as_text_is_preferred_over_a_legend():
    regions = [Region("figure", (0, 100, 500, 400), 0), Region("caption", (0, 405, 500, 420), 0),
               Region("text", (0, 430, 500, 480), 0)]
    paper = _assemble(regions, [_at("u=0.05 u=0.20", 0, 405, 500, 420),
                                _at("Figure 1. Effect of bias.", 0, 430, 500, 480)])
    assert paper.figures[0].caption == "Figure 1. Effect of bias."
    assert paper.figures[0].label == "Figure 1"


def test_caption_outside_every_region_is_recovered():
    regions = [Region("figure", (0, 100, 500, 400), 0)]
    paper = _assemble(regions, [_at("Fig", 0, 410, 30, 425), _at("1.", 35, 410, 50, 425),
                                _at("Traps", 55, 410, 90, 425)])
    assert paper.figures[0].caption == "Fig 1. Traps"


def test_a_sentence_about_a_figure_is_not_its_caption():
    regions = [Region("figure", (0, 100, 500, 400), 0), Region("text", (0, 410, 500, 450), 0)]
    paper = _assemble(regions, [_at("Figure 2 shows the decline.", 0, 410, 500, 450)])
    assert paper.figures[0].label is None
    assert "Figure 2 shows" in paper.sections[0].text


def test_a_figure_does_not_take_the_caption_of_one_in_the_next_column():
    regions = [Region("figure", (0, 100, 480, 400), 0), Region("caption", (520, 100, 1000, 150), 0),
               Region("figure", (520, 160, 1000, 400), 0)]
    paper = _assemble(regions, [_at("Figure 3. Elsewhere.", 520, 100, 1000, 150)])
    assert [f.label for f in paper.figures] == [None, "Figure 3"]


def test_a_caption_beside_its_figure_is_used():
    regions = [Region("figure", (0, 100, 600, 400), 0), Region("text", (620, 100, 1000, 200), 0)]
    paper = _assemble(regions, [_at("Figure 1. To the side.", 620, 100, 1000, 200)])
    assert paper.figures[0].label == "Figure 1"
    assert paper.sections == []


def test_figure_legends_without_figures_stay_in_the_text():
    regions = [Region("title", (0, 0, 1000, 40), 0), Region("text", (0, 60, 1000, 100), 0),
               Region("caption", (0, 120, 1000, 160), 0)]
    paper = _assemble(regions, [_at("Figure legends", 0, 0, 1000, 40),
                                _at("Figure 1. Dose response.", 0, 60, 1000, 100),
                                _at("Figure 2. Survival.", 0, 120, 1000, 160)])
    assert paper.sections[0].text == "Figure 1. Dose response. Figure 2. Survival."


def test_uncaptioned_logo_is_not_a_figure():
    assert _assemble([Region("figure", (0, 0, 120, 50), 0)], []).figures == []


def test_broken_words_are_rejoined():
    # The space stored after a ligature is drawn about 2 px wide, a real one 5 or more.
    blocks = [_at("differ" + SOFT_HYPHEN, 900, 0, 950, 20), _at("ent", 0, 30, 30, 50),
              _at("signifi", 38, 30, 90, 50), _at("cance", 92, 30, 130, 50), _at(",", 130, 30, 132, 50)]
    assert join_blocks(blocks) == "different significance,"


def test_words_that_end_in_fl_stay_apart():
    blocks = [_at("fl/fl", 0, 0, 40, 20), _at("mice,", 46, 0, 80, 20), _at("90", 86, 0, 100, 20),
              _at("fl", 106, 0, 114, 20), _at("in", 120, 0, 130, 20), _at("wi-fi", 136, 0, 170, 20),
              _at("test", 0, 30, 30, 50)]
    assert join_blocks(blocks) == "fl/fl mice, 90 fl in wi-fi test"


def test_title_is_the_largest_heading_on_the_first_page():
    regions = [Region("title", (0, 0, 300, 20), 0), Region("title", (0, 40, 900, 80), 0),
               Region("title", (0, 100, 300, 120), 0)]
    text = [_at("RESEARCH ARTICLE", 0, 2, 300, 18), _at("Insects are declining", 0, 40, 900, 80),
            _at("Abstract", 0, 102, 300, 118)]
    assert guess_title(regions, text) == "Insects are declining"
    assert guess_title([], text) is None


def test_a_reference_that_starts_with_a_doi_is_kept():
    regions = [Region("text", (0, 0, 500, 100), 0)]
    paper = _assemble(regions, [_at("doi:10.1371/journal.pbio.1", 0, 0, 300, 20),
                                _at("18. Smith J, A study of flies.", 0, 30, 300, 50)])
    assert "18. Smith J" in paper.sections[0].text


@pytest.mark.parametrize("caption, label", [
    ("Table 1 Characteristics", "Table 1"), ("Extended Data Fig. 2 | Controls", "Figure 2"),
    ("Supplementary Figure 3. Blots", "Figure 3")])
def test_captions_in_other_styles_stay_with_their_figure(caption, label):
    regions = [Region("figure", (0, 0, 500, 300), 0), Region("caption", (0, 310, 500, 340), 0),
               Region("table", (0, 500, 500, 700), 0), Region("caption", (0, 460, 500, 490), 0)]
    paper = _assemble(regions, [_at("Fig. 1. Dose.", 0, 310, 500, 340), _at(caption, 0, 460, 500, 490)])
    assert [f.label for f in paper.figures] == ["Figure 1", label]


def test_a_line_only_the_smaller_box_covers_is_kept():
    regions = [Region("text", (0, 0, 500, 100), 0), Region("text", (0, 50, 500, 118), 0)]
    paper = _assemble(regions, [_at("Main.", 0, 40, 500, 60), _at("Last line.", 0, 103, 500, 117)])
    assert paper.sections[0].text == "Main. Last line."


def test_a_decimal_point_keeps_its_space():
    assert join_blocks([_at("p", 0, 0, 5, 10), _at("<", 8, 0, 13, 10), _at(".05", 16, 0, 30, 10)]) == "p < .05"


def test_a_blank_page_does_not_stop_the_paper():
    pages = [_page(), Page(index=1, image=Image.new("RGB", (100, 100), "white")),
             Page(index=2, image=Image.new("RGB", (100, 100), "white"))]
    regions = {0: [Region("text", (0, 0, 100, 20), 0)], 1: [], 2: [Region("margin", (0, 90, 100, 100), 2)]}
    text = {0: [_tb("Body.", 0, 20)], 1: [], 2: [_tb("3", 90, 100, page=2)]}
    paper = assemble("pdf-abc", None, pages, text, regions, CaptionTextUnderstander())
    assert [s.text for s in paper.sections] == ["Body."]
