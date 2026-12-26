"""Decide what to search for, with a language model's help.

A question with several parts, searched once as a whole, tends to find sources for
only its loudest part. So a generator that can plan searches does two extra things:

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
