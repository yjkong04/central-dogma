"""Splitting questions and searching again. Pure/offline."""

import json

import pytest

import api.generation as gen
import api.pipeline as pipeline_mod
from api.config import Settings
from api.pipeline import answer_question
from api.planning import read_parts, read_searches, without_searches
from api.schemas import AskRequest, Modality
from api.store import DemoStore, Record
from evaluation.harness import _Recorder


@pytest.mark.parametrize("reply", ["ONE", " one\n", "", "PART: only one", "It asks one thing.\n\nONE",
                                   "I can't answer this.\n- HALP score?\n- Another score?"])
def test_a_question_with_one_part_is_not_split(reply):
    assert read_parts(reply) == []


def test_parts_are_cleaned_and_capped():
    reply = "Two things:\nPART: lactate macrophages\npart: \"lactate inflammasome\"\nPART: Lactate macrophages\nPART: x\nPART: c d\nPART: e f"
    assert read_parts(reply) == ["lactate macrophages", "lactate inflammasome", "c d"]
    assert all(len(p) <= 300 for p in read_parts("PART: " + "a" * 999 + "\nPART: " + "b" * 999))


def test_search_requests_are_read_and_removed():
    answer = "It plateaus [S1].\n\nSEARCH: a b c\nsearch: d e f\nSEARCH: g h i"
    assert read_searches(answer) == ["a b c", "d e f"]
    assert without_searches(answer) == "It plateaus [S1]."
    assert read_searches("They search: nothing found [S1].") == []


@pytest.mark.parametrize("request_", ["\n\nSEARCH: a b c", " SEARCH: a b c", "\n1. SEARCH: a b c",
                                      "\n**SEARCH:** a b c", "\n**SEARCH**: a b c", "\nSEARCH:\na b c"])
def test_search_requests_are_found_however_they_are_written(request_):
    answer = "Not covered [S1]." + request_
    assert read_searches(answer) == ["a b c"]
    assert without_searches(answer) == "Not covered [S1]."


def _passage(paper, text):
    return Record(paper_id=paper, source_id=f"{paper}:c0", modality=Modality.TEXT, text=text, section="Results")


STORE = DemoStore(records=[
    _passage("A", "lactate macrophages polarization"),
    _passage("B", "pyroptosis caspase inflammasome"),
])


class _Planner:
    """Splits into `parts`, then gives `replies` in turn."""

    def __init__(self, parts=(), replies=("x [S1]",)):
        self.parts, self.replies, self.contexts, self.asked = list(parts), list(replies), [], []

    def split(self, question):
        return self.parts

    def generate(self, question, citations, may_search=False):
        self.contexts.append([c.paper_id for c in citations])
        self.asked.append(may_search)
        return self.replies[len(self.asked) - 1]


def _ask(generator):
    return answer_question(AskRequest(question="lactate effects"), STORE, generator)


def test_each_part_is_searched():
    whole, parts = _Planner(), _Planner(parts=["lactate macrophages", "caspase inflammasome"])
    _ask(whole)
    _ask(parts)
    assert whole.contexts == [["A"]]
    assert sorted(parts.contexts[0]) == ["A", "B"]


def test_searches_once_more_when_the_model_asks():
    g = _Planner(replies=["Only A [S1].\nSEARCH: caspase inflammasome", "Both [S1][S2]."])
    resp = _ask(g)
    assert g.contexts[0] == ["A"] and sorted(g.contexts[1]) == ["A", "B"]
    assert g.asked == [True, False]
    assert resp.answer == "Both [1][2]."
    assert {c.paper_id for c in resp.citations} == {"A", "B"}


def test_never_searches_a_third_time():
    g = _Planner(replies=["Only A [S1].\nSEARCH: caspase", "Both [S1][S2].\nSEARCH: something else"])
    assert _ask(g).answer == "Both [1][2]."
    assert len(g.asked) == 2


def test_first_answer_stands_when_the_search_finds_nothing_new():
    g = _Planner(replies=["Only A [S1].\nSEARCH: lactate"])
    assert _ask(g).answer == "Only A [1]."
    assert len(g.asked) == 1


@pytest.mark.parametrize("second", ["", "SEARCH: something else"])
def test_first_answer_stands_when_the_second_is_empty(second):
    g = _Planner(replies=["Only A [S1].\nSEARCH: caspase inflammasome", second])
    resp = _ask(g)
    assert resp.answer == "Only A [1]."
    assert [c.paper_id for c in resp.citations] == ["A"]


def test_failing_to_split_does_not_lose_the_answer():
    class Broken(_Planner):
        def split(self, question):
            raise RuntimeError("throttled")

    assert _ask(Broken()).status == "answered"


def test_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(pipeline_mod, "get_settings", lambda: Settings(search_by_parts=False))
    g = _Planner(parts=["lactate macrophages", "caspase inflammasome"])
    _ask(g)
    assert g.contexts == [["A"]] and g.asked == [False]


def test_bedrock_splits_and_offers_the_search_only_when_allowed(monkeypatch):
    calls = []

    class Client:
        def invoke_model(self, modelId, body):
            calls.append(json.loads(body))
            reply = json.dumps({"content": [{"type": "text", "text": "PART: a b c\nPART: d e f"}]}).encode()
            return {"body": type("B", (), {"read": lambda self: reply})()}

    monkeypatch.setattr(gen, "_boto3_client", lambda region: Client())
    g = gen.BedrockGenerator("m", "us-east-1")
    assert g.split("abc and def?") == ["a b c", "d e f"]
    g.generate("q", [], may_search=True)
    g.generate("q", [])
    assert calls[0]["max_tokens"] == 200
    assert ["SEARCH:" in c["system"] for c in calls] == [False, True, False]


def test_first_answer_stands_when_the_second_call_fails():
    class _Fails(_Planner):
        def generate(self, question, citations, may_search=False):
            if not may_search:
                raise RuntimeError("throttled")
            return super().generate(question, citations, may_search)

    g = _Fails(replies=["Only A [S1].\nSEARCH: caspase inflammasome"])
    assert _ask(g).answer == "Only A [1]."


def test_first_answer_stands_when_the_second_search_fails():
    class _Fails(DemoStore):
        def search_text(self, query, *args):
            if "caspase" in query:
                raise RuntimeError("database down")
            return super().search_text(query, *args)

    g = _Planner(replies=["Only A [S1].\nSEARCH: caspase inflammasome"])
    resp = answer_question(AskRequest(question="lactate effects"), _Fails(records=STORE.records), g)
    assert resp.answer == "Only A [1]."


@pytest.mark.parametrize("second", ["", "SEARCH: something else"])
def test_evaluation_scores_the_answer_that_was_returned(second):
    recorder = _Recorder(_Planner(replies=["Only A [S1].\nSEARCH: caspase inflammasome", second]))
    assert _ask(recorder).answer == "Only A [1]."
    assert [c.paper_id for c in recorder.context] == ["A"]
    assert recorder.raw_answer.startswith("Only A")
