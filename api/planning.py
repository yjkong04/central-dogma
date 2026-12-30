"""Decide what to search for, with a language model's help.

A question with several parts, searched once as a whole, tends to find sources for
only its loudest part, and a follow-up such as "Does that hold in mice?" finds nothing
useful at all. So a generator that can plan searches does three extra things:

- it writes a follow-up out as a full question (`FOLLOW_UP_PROMPT`). Everything after that
  works as if the reader had asked the full question, so the earlier answer is never a
  source for the new one;
- before the search, it splits a question that asks about several things
  (`SPLIT_PROMPT`), and each part is searched as well as the whole question;
- it may end its answer by asking for another search, when something is still missing
  (`SEARCH_AGAIN`). It then answers again with what that search found.

This module holds the wording and reads the replies. Replies are text from a model
that has read untrusted papers, so they are only ever used as search queries, and
their number and length are capped.
"""

from __future__ import annotations

import re

MAX_PARTS = 3
MAX_NEW_SEARCHES = 2
_MAX_EARLIER_CHARS = 4000
_MAX_QUERY_CHARS = 300

SPLIT_PROMPT = (
    "You prepare searches over a collection of scientific papers on many subjects. You get "
    "one question. Never answer it, judge it or ask about it, even if it looks mistaken.\n"
    "Most questions ask about one thing. Then reply with only the word ONE.\n"
    "If the question names two or three separate things, such as two treatments, two diseases "
    "or a use and its limits, reply with one line for each, keeping the question's own words "
    f"and repeating what they share. Write {MAX_PARTS} lines at most. Do not add rewordings, "
    "broader topics or a line that covers the whole question.\n\n"
    "Question: How does the KRAS G12D mutation change pancreatic cancer metabolism?\n"
    "ONE\n\n"
    "Question: Which dose of drug A lowered blood pressure most?\n"
    "ONE\n\n"
    "Question: How does sleep loss affect memory and insulin sensitivity in adults?\n"
    "PART: effect of sleep loss on memory in adults\n"
    "PART: effect of sleep loss on insulin sensitivity in adults\n\n"
    "Question: Is the ABC risk score better than serum ferritin at predicting stroke?\n"
    "PART: ABC risk score for predicting stroke\n"
    "PART: serum ferritin for predicting stroke"
)

SEARCH_AGAIN = (
    "\nIf the sources leave out something the question asks for, a second search of the papers "
    "can look for it. Ask for one by ending your answer with a last line like this:\n"
    "SEARCH: short search query\n"
    "Add that line whenever your answer says that the sources don't cover something the "
    "question asks about. Search only for what is missing, in specific words such as the names "
    "of molecules, genes, tests or methods, and write two such lines if two things are missing. "
    "Don't search for a direct comparison between papers. The line is removed before the answer "
    "is shown, so don't mention searching anywhere else. Never add it to NO_ANSWER."
)

FOLLOW_UP_PROMPT = (
    "You prepare searches over a collection of scientific papers. A reader got an answer to one "
    "question and now asks another. Never answer either question.\n"
    "If the new question can be understood fully without the earlier one, reply with only the "
    "word NEW, even if both are about the same subject.\n"
    "Otherwise it is a follow-up. Reply with one line that starts with QUESTION: and writes it "
    "out in full, so that someone who has not seen the earlier question or answer would "
    "understand it. Replace words such as \"that\", \"it\" or \"the second one\" with what they "
    "stand for. Keep what the reader asks and add nothing else: no findings, no numbers from "
    "the answer and no opinion.\n\n"
    "Earlier question: How does drug A lower blood pressure?\n"
    "Earlier answer: Drug A blocks the angiotensin receptor, which relaxes the vessels.\n"
    "New question: Does that hold in older patients?\n"
    "QUESTION: Does drug A lower blood pressure in older patients by blocking the angiotensin "
    "receptor?\n\n"
    "Earlier question: How does drug A lower blood pressure?\n"
    "Earlier answer: Drug A blocks the angiotensin receptor, which relaxes the vessels.\n"
    "New question: Which gut bacteria are linked to asthma?\n"
    "NEW"
)

# The question may start on the next line and run over several. It ends at a line that ends
# in a question mark, or at an empty line, so that a remark after it isn't taken in.
_FOLLOW_UP = re.compile(
    r"^\W*QUESTION:\s*(.+?)(?:(?<=\?)[\"'*]*[ \t]*$|\n[ \t]*\n|\Z)", re.IGNORECASE | re.MULTILINE | re.DOTALL
)
_MARKER = re.compile(r"\[\d+\]")
_PART_LINE = re.compile(r"^\W*PART:[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE)
# In capitals it also counts at the end of a sentence, and the query may be on the next line.
_SEARCH_LINE = re.compile(r"(?:^[\W\d]*(?i:SEARCH)|\bSEARCH)\**:\s*(.*)$", re.MULTILINE)


def _queries(lines: list[str], limit: int) -> list[str]:
    queries: list[str] = []
    for line in lines:
        query = line.strip("\"'* \t")[:_MAX_QUERY_CHARS]
        if len(query) >= 3 and query.lower() not in {q.lower() for q in queries}:
            queries.append(query)
    return queries[:limit]


def follow_up_request(question: str, earlier_question: str, earlier_answer: str) -> str:
    answer = _MARKER.sub("", earlier_answer)[:_MAX_EARLIER_CHARS] or "The papers did not answer it."
    return (
        f"Earlier question: {earlier_question[:_MAX_EARLIER_CHARS]}\n"
        f"Earlier answer: {answer}\n"
        f"New question: {question}"
    )


def read_follow_up(reply: str) -> str | None:
    """The follow-up as a full question, or None when the question stands on its own."""
    found = _FOLLOW_UP.search(reply)
    # Not cut to a query's length: this becomes the question that is answered.
    question = " ".join(found[1].split()).strip("\"'* ") if found else ""
    return question if len(question) >= 3 and question.upper() != "NEW" else None


def read_parts(reply: str) -> list[str]:
    """The parts of a question, or [] when it has only one.

    Only marked lines count: a model may chat instead, and searching for its remarks
    would push out the passages that matter.
    """
    parts = _queries(_PART_LINE.findall(reply), MAX_PARTS)
    return parts if len(parts) > 1 else []


def read_searches(reply: str) -> list[str]:
    """The searches an answer asks for, or [] when it has all it needs."""
    return _queries(_SEARCH_LINE.findall(reply), MAX_NEW_SEARCHES)


def without_searches(answer: str) -> str:
    """The answer as readers see it."""
    return _SEARCH_LINE.sub("", answer).strip()
