"""The free deployment: Gemini answers, papers from S3, and the Vercel entrypoint."""

import importlib
import io
import json
import sys
import urllib.error

import pytest
from fastapi.testclient import TestClient

import api.config as cfg
import api.generation as gen
from api.schemas import Citation, Modality


def _citation(**changes):
    base = dict(modality=Modality.TEXT, paper_id="P", source_id="P:c1", section="Results",
                figure_label=None, image_uri=None, snippet="response rose", score=0.8)
    return Citation(**{**base, **changes})


class _Resp(io.BytesIO):
    pass


def _gemini(monkeypatch, payload):
    calls = []

    def urlopen(req, timeout):
        calls.append(req)
        if isinstance(payload, Exception):
            raise payload
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(gen.urllib.request, "urlopen", urlopen)
    return gen.GeminiGenerator("some-model", "secret-key"), calls


def _says(*parts):
    return {"candidates": [{"content": {"parts": list(parts)}}]}


def test_gemini_gets_the_rules_the_sources_and_the_figure(monkeypatch):
    g, calls = _gemini(monkeypatch, _says({"text": "hidden", "thought": True}, {"text": "It rose [S1]."}))
    monkeypatch.setattr(gen, "_fetch_image_bytes", lambda url: (b"img", "image/webp"))
    figure = _citation(modality=Modality.FIGURE, figure_label="Figure 1", image_uri="https://x/f.webp")

    assert g.generate("what happens?", [_citation(), figure]) == "It rose [S1]."
    body = json.loads(calls[0].data)
    assert body["systemInstruction"]["parts"][0]["text"] == gen._SYSTEM
    parts = body["contents"][0]["parts"]
    assert parts[-1] == {"text": "Question: what happens?"}
    assert {"inlineData": {"mimeType": "image/webp", "data": "aW1n"}} in parts
    assert calls[0].get_header("X-goog-api-key") == "secret-key"
    assert "secret-key" not in calls[0].full_url


@pytest.mark.parametrize("payload", [_says({"text": "NO_ANSWER"}), {"promptFeedback": {}},
                                     {"candidates": [{"finishReason": "SAFETY"}]}])
def test_no_reply_from_gemini_is_a_refusal(monkeypatch, payload):
    g, _ = _gemini(monkeypatch, payload)
    assert g.generate("q", [_citation()]) == ""


def test_used_up_quota_is_told_apart_from_other_failures(monkeypatch):
    for code, error in ((429, gen.GeneratorBusy), (500, gen.GeneratorUnavailable)):
        g, _ = _gemini(monkeypatch, urllib.error.HTTPError("u", code, "m", {}, None))
        with pytest.raises(error):
            g.generate("q", [_citation()])


def test_a_gemini_timeout_is_not_a_crash(monkeypatch):
    g, _ = _gemini(monkeypatch, TimeoutError())
    with pytest.raises(gen.GeneratorUnavailable):
        g.generate("q", [_citation()])


def test_gemini_needs_a_key():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        gen.GeminiGenerator("some-model", "")


def test_papers_link_to_the_images_beside_them(monkeypatch):
    import scripts.build_free_demo as m

    xml = (b'<article xmlns:xlink="http://www.w3.org/1999/xlink"><article-title>T</article-title><body>'
           b'<sec><title>Results</title><p>Text.</p></sec>'
           b'<fig id="f1"><label>Fig 1</label><caption>c</caption><graphic xlink:href="a-g001.tif"/></fig>'
           b'<fig id="f2"><label>Fig 2</label><caption>c</caption><graphic xlink:href="gone.jpg"/></fig>'
           b'</body></article>')
    listing = b"<r><Key>PMC1.1/PMC1.1.pdf</Key><Key>PMC1.1/a-g001.webp</Key></r>"
    monkeypatch.setattr(m, "_get", lambda url: listing if "list-type" in url else xml)
    paper = m.load_from_s3("PMC1")
    assert paper.title == "T"
    assert [f.image_uri for f in paper.figures] == [
        "https://pmc-oa-opendata.s3.amazonaws.com/PMC1.1/a-g001.webp", None]


def test_a_changed_model_file_stops_the_build(monkeypatch, tmp_path):
    import scripts.build_free_demo as m

    monkeypatch.setattr(m, "_get", lambda url: b"something else")
    with pytest.raises(SystemExit):
        m.fetch_model(tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def site(monkeypatch):
    """The Vercel app over the built-in demo store, set to Gemini, with a model that never calls out."""
    for name, value in (("STORE_BACKEND", "demo"), ("EMBEDDER", "hashing"), ("GENERATOR", "gemini"),
                        ("GEMINI_API_KEY", "k")):
        monkeypatch.setenv(f"CENTRALDOGMA_{name}", value)
    cfg.get_settings.cache_clear()
    import api.main as main
    importlib.reload(main)
    monkeypatch.delitem(sys.modules, "api.vercel", raising=False)
    vercel = importlib.import_module("api.vercel")
    monkeypatch.setattr(gen.GeminiGenerator, "_reply", lambda *args: "Response rises [S1].")
    yield TestClient(vercel.app)
    sys.modules.pop("api.vercel", None)
    monkeypatch.undo()
    cfg.get_settings.cache_clear()
    importlib.reload(main)


def _ask(site, country=None):
    headers = {"x-vercel-ip-country": country} if country else {}
    return site.post("/api/ask", json={"question": "How does response change with dose?"}, headers=headers)


def test_site_serves_the_api_under_its_prefix(site):
    assert site.get("/api/health").json()["generator"] == "gemini"
    assert _ask(site, "KR").json()["answer"].startswith("Response rises")


@pytest.mark.parametrize("country", ["DE", "GB", "CH", "NO", "gf"])
def test_no_answers_where_free_gemini_is_not_allowed(site, country):
    resp = _ask(site, country)
    assert resp.status_code == 451 and "country" in resp.json()["detail"]


def test_an_unknown_country_is_refused_only_on_vercel(site, monkeypatch):
    assert _ask(site).status_code == 200
    monkeypatch.setenv("VERCEL", "1")
    assert _ask(site).status_code == 451


def test_the_daily_cap_counts_questions_under_the_prefix(site, monkeypatch):
    monkeypatch.setenv("CENTRALDOGMA_DEMO_DAILY_CAP", "1")
    cfg.get_settings.cache_clear()
    importlib.reload(sys.modules["api.main"])
    monkeypatch.delitem(sys.modules, "api.vercel")
    capped = TestClient(importlib.import_module("api.vercel").app)
    monkeypatch.setattr(gen.GeminiGenerator, "_reply", lambda *args: "Response rises [S1].")
    assert [_ask(capped, "KR").status_code for _ in range(2)] == [200, 429]


def test_a_failing_model_asks_the_reader_to_retry(site, monkeypatch):
    def fail(*args):
        raise gen.GeneratorUnavailable

    monkeypatch.setattr(gen.GeminiGenerator, "_reply", fail)
    assert _ask(site, "KR").status_code == 503


def test_used_up_quota_reaches_the_reader_as_a_message(site, monkeypatch):
    def busy(*args):
        raise gen.GeneratorBusy

    monkeypatch.setattr(gen.GeminiGenerator, "_reply", busy)
    resp = _ask(site, "KR")
    assert resp.status_code == 429 and "limit" in resp.json()["detail"]


def test_a_follow_up_over_the_quota_is_not_searched_as_it_stands(site, monkeypatch):
    calls = []

    def busy(*args):
        calls.append(args)
        raise gen.GeneratorBusy

    monkeypatch.setattr(gen.GeminiGenerator, "_reply", busy)
    previous = {"question": "What happens?", "answer": "It rises.", "paper_ids": []}
    resp = site.post("/api/ask", json={"question": "In mice too?", "previous": previous})
    assert resp.status_code == 429 and len(calls) == 1
