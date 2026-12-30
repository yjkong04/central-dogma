"""Splitting questions and searching again. Pure/offline."""

import json

import pytest

import api.generation as gen
import api.pipeline as pipeline_mod
from api.config import Settings
from api.pipeline import answer_question
from api.planning import follow_up_request, read_follow_up, read_parts, read_searches, without_searches
from api.schemas import AskRequest, Modality, Previous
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


PREVIOUS = Previous(question="lactate macrophages?", answer="It does [1].", paper_ids=["B"])


class _FollowUps(_Planner):
    def __init__(self, full, **kwargs):
        super().__init__(**kwargs)
        self.full, self.questions = full, []

    def follow_up(self, question, previous):
        if isinstance(self.full, Exception):
            raise self.full
        return self.full

    def generate(self, question, citations, may_search=False):
        self.questions.append(question)
        return super().generate(question, citations, may_search)


def test_a_follow_up_is_read_only_from_its_marked_line():
    assert read_follow_up("QUESTION: Does A work in mice?") == "Does A work in mice?"
    assert read_follow_up("NEW") is None
    assert read_follow_up("I can't tell what this refers to.") is None


@pytest.mark.parametrize("reply", [
    "QUESTION: Does A work\nin mice?",
    "QUESTION:\nDoes A work in mice?",
    "**QUESTION:** Does A\nwork in\nmice?**\nI replaced \"that\" with A.",
    "QUESTION: \"Does A work in mice?\"\n\nThis is a follow-up.",
])
def test_a_follow_up_is_read_over_several_lines_without_remarks(reply):
    assert read_follow_up(reply) == "Does A work in mice?"


def test_a_follow_up_without_a_question_mark_ends_at_an_empty_line():
    assert read_follow_up("QUESTION: Compare A and B\nin mice\n\nHope this helps.") == "Compare A and B in mice"
    assert read_follow_up("QUESTION: NEW") is None


def test_a_long_follow_up_keeps_its_end():
    question = "Does A " + "work in older patients and " * 40 + "harm the liver?"
    assert read_follow_up(f"QUESTION: {question}") == question


def test_the_earlier_answer_is_sent_without_its_citation_numbers():
    text = follow_up_request("and in mice?", "Does A work?", "Yes [1][2].")
    assert text == "Earlier question: Does A work?\nEarlier answer: Yes .\nNew question: and in mice?"
    assert "did not answer" in follow_up_request("why?", "Does A work?", "")


def test_a_follow_up_is_answered_as_a_full_question_with_the_papers_before():
    g = _FollowUps("lactate polarization", replies=["Yes [S1]."])
    resp = answer_question(AskRequest(question="and that?", previous=PREVIOUS), STORE, g)
    assert g.questions == ["lactate polarization"] == [resp.question]
    # B shares no word with the question, so its own search finds nothing here either.
    assert g.contexts == [["A"]]
    assert resp.papers_searched == 2


def test_the_papers_before_are_searched_on_their_own():
    asked = []

    class _Spy(DemoStore):
        def search_text(self, query, k, paper_ids=None):
            asked.append((query, paper_ids))
            return super().search_text(query, k, paper_ids)

    store = _Spy(records=STORE.records)
    answer_question(AskRequest(question="and that?", previous=PREVIOUS), store, _FollowUps("lactate"))
    assert asked == [("lactate", None), ("lactate", ["B"])]
    # The paper that the reader chose is the only one searched.
    asked.clear()
    answer_question(AskRequest(question="and that?", previous=PREVIOUS, paper_id="A"), store, _FollowUps("lactate"))
    assert asked == [("lactate", ["A"])]
    # A new question leaves the earlier papers alone.
    asked.clear()
    answer_question(AskRequest(question="lactate effects", previous=PREVIOUS), store, _FollowUps(None))
    assert asked == [("lactate effects", None)]


def test_a_question_is_taken_as_it_stands_when_reading_the_follow_up_fails():
    g = _FollowUps(RuntimeError("throttled"))
    resp = answer_question(AskRequest(question="lactate effects", previous=PREVIOUS), STORE, g)
    assert resp.status == "answered" and resp.question == "lactate effects"


def test_generators_that_cannot_read_follow_ups_say_so():
    resp = answer_question(AskRequest(question="lactate effects", previous=PREVIOUS), STORE, _Planner())
    assert resp.question is None


def test_an_answer_survives_a_failed_paper_count():
    class _NoCount(DemoStore):
        def paper_count(self):
            raise RuntimeError("database down")

    resp = answer_question(AskRequest(question="lactate effects"), _NoCount(records=STORE.records), _Planner())
    assert resp.status == "answered" and resp.papers_searched is None


def test_bedrock_writes_a_follow_up_out_in_full(monkeypatch):
    sent = []

    class _Claude:
        def invoke_model(self, modelId, body):
            sent.append(json.loads(body))
            reply = json.dumps({"content": [{"type": "text", "text": "QUESTION: Does A work in mice?"}]})
            return {"body": type("B", (), {"read": lambda self: reply.encode()})()}

    monkeypatch.setattr(gen, "_boto3_client", lambda region: _Claude())
    g = gen.BedrockGenerator("anthropic.claude-haiku-4-5-20251001-v1:0", "us-east-1")
    assert g.follow_up("and in mice?", PREVIOUS) == "Does A work in mice?"
    assert "New question: and in mice?" in sent[0]["messages"][0]["content"][0]["text"]


def test_a_follow_up_that_was_cut_off_is_taken_as_it_stands(monkeypatch):
    class _Claude:
        def invoke_model(self, modelId, body):
            reply = json.dumps({"stop_reason": "max_tokens", "content": [{"type": "text", "text": "QUESTION: Does A work in"}]})
            return {"body": type("B", (), {"read": lambda self: reply.encode()})()}

    monkeypatch.setattr(gen, "_boto3_client", lambda region: _Claude())
    g = gen.BedrockGenerator("anthropic.claude-haiku-4-5-20251001-v1:0", "us-east-1")
    assert g.follow_up("and in mice?", PREVIOUS) is None
