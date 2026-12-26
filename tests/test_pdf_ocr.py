from PIL import Image

from ingest.pdf.ocr import needs_ocr, text_for_page
from ingest.pdf.types import Page, TextBlock


def _page(texts: list[str]) -> Page:
    blocks = [TextBlock(text=t, bbox=(0, 0, 1, 1), page=0) for t in texts]
    return Page(index=0, image=Image.new("RGB", (8, 8)), native_text=blocks)


class FakeOcr:
    def run(self, image, page):
        return [TextBlock(text="ocr text here", bbox=(0, 0, 1, 1), page=page)]


def test_needs_ocr_true_when_text_layer_is_sparse():
    assert needs_ocr(_page([])) is True
    assert needs_ocr(_page(["hi"])) is True  # < 20 chars


def test_needs_ocr_false_when_text_layer_is_rich():
    assert needs_ocr(_page(["this page already has plenty of embedded text"])) is False


def test_text_for_page_uses_native_when_present():
    page = _page(["this page already has plenty of embedded text"])
    out = text_for_page(page, FakeOcr())
    assert out == page.native_text  # native kept, OCR not invoked


def test_text_for_page_falls_back_to_ocr_when_sparse():
    out = text_for_page(_page([]), FakeOcr())
    assert len(out) == 1 and out[0].text == "ocr text here"


def test_ocr_model_is_not_loaded_until_a_page_needs_it(monkeypatch):
    import ingest.pdf.ocr as ocr

    def fail():
        raise AssertionError("loaded for a page that has text")

    monkeypatch.setattr(ocr, "_doctr_model", fail)
    page = _page(["this page already has plenty of embedded text"])
    assert text_for_page(page, ocr.DoctrOcr()) == page.native_text


def test_worker_image_bakes_in_the_models_the_ocr_uses():
    # A model missing from the image is downloaded on Lambda, where the disk is read-only.
    from pathlib import Path

    import ingest.pdf.ocr as ocr

    dockerfile = (Path(__file__).parent.parent / "Dockerfile.worker").read_text()
    assert f"ocr_predictor('{ocr.DETECTOR}', '{ocr.RECOGNIZER}', pretrained=True)" in dockerfile
