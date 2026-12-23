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


def _tolerant(run, typed: str):
    """Run a query as typed, or as plain words if the index cannot read it."""
    try:
        return run(typed)  # brackets and NEAR() work for those who know them
    except OperationalError:
        return run(plain_query(typed) or '""')


def search(engine, typed: str, since: str = "0000-01-01", org_type: str | None = None) -> tuple[pd.DataFrame, int]:
    """(the best matching pages, how many match in all). The filters apply before the best are chosen."""
    def run(query: str) -> tuple[pd.DataFrame, int]:
        params = {"t": query, "s": since, "type": org_type}
        with engine.connect() as c:
            total = c.execute(text(f"SELECT COUNT(*) {_FROM}"), params).scalar()
        return pd.read_sql(text(f"""SELECT o.ods_code, o.name AS organisation, o.org_type, d.meeting_date, d.title, d.url, p.page_no, p.section,
                                           snippet(pages_fts, 0, '**', '**', ' … ', 48) AS snippet
                                    {_FROM} ORDER BY bm25(pages_fts) LIMIT {LIMIT}"""), engine, params=params), total

    return _tolerant(run, typed)


def by_organisation(engine, typed: str, since: str = "0000-01-01", org_type: str | None = None) -> pd.DataFrame:
    """How much of what each organisation published matches: `pages` matching, of `read`, as a percentage `share`."""
    def run(query: str) -> pd.DataFrame:
        params = {"t": query, "s": since, "type": org_type}
        with engine.connect() as c:
            found = c.execute(text(f"SELECT o.ods_code, o.name, COUNT(*) {_FROM} GROUP BY o.ods_code"), params).all()
            read = dict(c.execute(text("""SELECT d.ods_code, SUM(d.page_count) FROM documents d WHERE d.status = 'analysed'
                                          AND (d.meeting_date IS NULL OR d.meeting_date >= :s) GROUP BY d.ods_code"""), {"s": since}).all())
        df = pd.DataFrame(found, columns=["ods_code", "organisation", "pages"])
        df["read"] = df.ods_code.map(read).fillna(0).astype(int)
        df["share"] = (100 * df.pages / df["read"].where(df["read"] > 0)).fillna(0.0)
        return df.sort_values("pages", ascending=False).reset_index(drop=True)

    return _tolerant(run, typed)


def by_quarter(engine, typed: str, org_type: str | None = None) -> pd.DataFrame:
    """The share of dated pages matching in each quarter, and how many organisations it rests on."""
    def run(query: str) -> pd.DataFrame:
        params = {"t": query, "s": "0000-01-01", "type": org_type}
        with engine.connect() as c:
            found = c.execute(text(f"SELECT d.meeting_date, COUNT(*) {_FROM} AND d.meeting_date IS NOT NULL GROUP BY d.meeting_date"), params).all()
            read = c.execute(text("""SELECT d.meeting_date, d.ods_code, SUM(d.page_count) FROM documents d JOIN organisations o ON o.ods_code = d.ods_code
                                     WHERE d.status = 'analysed' AND d.meeting_date IS NOT NULL AND (:type IS NULL OR o.org_type = :type)
                                     GROUP BY d.meeting_date, d.ods_code"""), {"type": org_type}).all()
        def quarter(rows: list, cols: list[str]) -> pd.DataFrame:
            return pd.DataFrame(rows, columns=cols).assign(quarter=lambda x: pd.to_datetime(x.day).dt.to_period("Q").dt.start_time)

        whole = quarter(read, ["day", "ods_code", "read"]).groupby("quarter").agg(read=("read", "sum"), orgs=("ods_code", "nunique"))
        hits = quarter(found, ["day", "pages"]).groupby("quarter").pages.sum()
        out = whole.assign(pages=hits).fillna({"pages": 0}).reset_index()
        out["share"] = 100 * out.pages / out["read"].where(out["read"] > 0)
        return out.dropna(subset=["share"])

    return _tolerant(run, typed)
