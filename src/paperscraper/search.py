"""Search every page of every paper."""

from __future__ import annotations

import re

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

LIMIT = 300  # the best matches returned; the total is counted separately
_PART = re.compile(r'"([^"]*)"|([^\s,;()"]+)')
_JOIN = {"AND", "OR", "NOT"}
_FROM = """FROM pages_fts JOIN pages p ON p.id = pages_fts.rowid
           JOIN documents d ON d.id = p.document_id JOIN organisations o ON o.ods_code = d.ods_code
           WHERE pages_fts MATCH :t AND (d.meeting_date IS NULL OR d.meeting_date >= :s) AND (:type IS NULL OR o.org_type = :type)"""


def plain_query(typed: str) -> str:
    """What was typed, as a query the index can always read. Words with punctuation in them (A&E, out-of-area,
    O'Brien) are looked for as they are written; quotes, OR, AND, NOT and a closing * still work."""
    parts: list[str] = []
    for m in _PART.finditer(typed.replace("“", '"').replace("”", '"')):
        phrase, word = m.group(1), m.group(2)
        if word in _JOIN:
            if parts and parts[-1] not in _JOIN:  # needs something on its left
                parts.append(word)
            continue
        wanted = phrase if word is None else word
        if re.search(r"\w", wanted):
            ending = "*" if word and word.endswith("*") else ""
            parts.append('"' + wanted.strip("*") + '"' + ending)
    while parts and parts[-1] in _JOIN:
        parts.pop()
    return " ".join(parts)


def search(engine, typed: str, since: str = "0000-01-01", org_type: str | None = None) -> tuple[pd.DataFrame, int]:
    """(the best matching pages, how many match in all). The filters apply before the best are chosen."""
    def run(query: str) -> tuple[pd.DataFrame, int]:
        params = {"t": query, "s": since, "type": org_type}
        with engine.connect() as c:
            total = c.execute(text(f"SELECT COUNT(*) {_FROM}"), params).scalar()
        return pd.read_sql(text(f"""SELECT o.ods_code, o.name AS organisation, o.org_type, d.meeting_date, d.title, d.url, p.page_no, p.section,
                                           snippet(pages_fts, 0, '**', '**', ' … ', 48) AS snippet
                                    {_FROM} ORDER BY bm25(pages_fts) LIMIT {LIMIT}"""), engine, params=params), total

    try:
        return run(typed)  # brackets and NEAR() work for those who know them
    except OperationalError:
        return run(plain_query(typed) or '""')
