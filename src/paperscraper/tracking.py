"""How much of what boards publish is about each theme, and how that is changing.

The measure is the share of pages that mention a theme at least once. Unlike a score it means something on
its own ("9% of pages"), and a 400-page pack and a 5-page item can be compared, so a change in how many papers
are held does not look like a change in what boards discuss.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import pandas as pd
from sqlalchemy import bindparam, text

MIN_PAGES = 100  # fewer pages than this in a period say too little about an organisation
MIN_ORGS = 10  # fewer organisations than this in a quarter say too little about boards in general
SHIFT_DAYS = 90


@dataclass(frozen=True)
class Reading:
    """What was read. `read`: pages per organisation and meeting. `hits`: pages mentioning each theme."""

    read: pd.DataFrame
    hits: pd.DataFrame

    def only(self, org_type: str | None = None, since: date | None = None) -> Reading:
        def cut(df: pd.DataFrame) -> pd.DataFrame:
            if org_type:
                df = df[df.org_type == org_type]
            return df[df.meeting_date >= pd.Timestamp(since)] if since else df

        return Reading(cut(self.read), cut(self.hits))


def reading(engine, doc_types: list[str]) -> Reading:
    """Every dated, analysed paper of these types (["all"] for every type) from organisations still running."""
    which = "" if doc_types == ["all"] else "AND COALESCE(d.doc_type, 'board') IN :types"
    base = f"""FROM documents d JOIN organisations o ON o.ods_code = d.ods_code {{join}}
               WHERE d.status = 'analysed' AND o.status = 'active' AND d.meeting_date IS NOT NULL {which}"""

    def run(sql: str) -> pd.DataFrame:
        stmt = text(sql)
        if which:
            stmt = stmt.bindparams(bindparam("types", expanding=True))
        df = pd.read_sql(stmt, engine, params={"types": doc_types} if which else {})
        df["meeting_date"] = pd.to_datetime(df.meeting_date)
        return df

    who = "d.ods_code, o.name AS organisation, o.org_type, d.meeting_date"
    return Reading(
        run(f"SELECT {who}, SUM(COALESCE(d.page_count, 0)) AS pages, COUNT(*) AS papers {base.format(join='')} GROUP BY d.ods_code, d.meeting_date"),
        run(f"""SELECT {who}, m.theme, COUNT(DISTINCT m.document_id || ':' || m.page_no) AS pages
                {base.format(join='JOIN mentions m ON m.document_id = d.id')} GROUP BY d.ods_code, d.meeting_date, m.theme"""))


def share(r: Reading, by: list[str], themes: list[str]) -> pd.DataFrame:
    """Percent of pages mentioning each theme for each group in `by`, including the themes that never came up."""
    read = r.read.groupby(by).pages.sum() if by else pd.Series({0: r.read.pages.sum()})
    read = read[read > 0]
    if by:
        hits = r.hits.pivot_table(index=by, columns="theme", values="pages", aggfunc="sum")
    else:
        hits = r.hits.groupby("theme").pages.sum().to_frame(0).T
    wide = hits.reindex(index=read.index, columns=themes).astype(float).fillna(0).div(read, axis=0) * 100
    wide.columns.name = "theme"
    out = wide.stack().rename("share").reset_index()
    return out if by else out[["theme", "share"]]


def quarters(r: Reading, themes: list[str]) -> pd.DataFrame:
    """Share by quarter, with how many organisations each quarter rests on. Quarters with too few are left out."""
    def add(df: pd.DataFrame) -> pd.DataFrame:
        return df.assign(quarter=df.meeting_date.dt.to_period("Q").dt.start_time)

    r = Reading(add(r.read), add(r.hits))
    orgs = r.read.groupby("quarter").ods_code.nunique().rename("orgs")
    out = share(r, ["quarter"], themes).merge(orgs, on="quarter")
    return out[out.orgs >= MIN_ORGS].reset_index(drop=True)


def shifts(r: Reading, themes: list[str], today: date | None = None, days: int = SHIFT_DAYS) -> pd.DataFrame:
    """Each organisation's share for each theme in the last `days` against the `days` before, in percentage
    points. Only organisations with enough pages in both periods, so like is compared with like."""
    now = pd.Timestamp(today or date.today())
    mid, start = now - pd.Timedelta(days=days), now - pd.Timedelta(days=2 * days)

    def label(df: pd.DataFrame) -> pd.DataFrame:
        df = df[(df.meeting_date > start) & (df.meeting_date <= now)]
        return df.assign(part=(df.meeting_date > mid).map({True: "recent", False: "previous"}))

    cols = ["ods_code", "organisation", "org_type", "theme", "previous", "recent", "change"]
    read, hits = label(r.read), label(r.hits)
    pages = read.pivot_table(index="ods_code", columns="part", values="pages", aggfunc="sum").reindex(columns=["previous", "recent"])
    both = pages.index[(pages >= MIN_PAGES).all(axis=1)]
    if not len(both):
        return pd.DataFrame(columns=cols)
    sub = Reading(read[read.ods_code.isin(both)], hits[hits.ods_code.isin(both)])
    out = share(sub, ["ods_code", "organisation", "org_type", "part"], themes).pivot_table(
        index=["ods_code", "organisation", "org_type", "theme"], columns="part", values="share").reset_index()
    out["change"] = out.recent - out.previous
    out.columns.name = None
    return out[cols].sort_values("change", ascending=False).reset_index(drop=True)


def overall(moves: pd.DataFrame) -> pd.DataFrame:
    """The typical change per theme: each organisation counts once, however long its papers are."""
    if moves.empty:
        return pd.DataFrame(columns=["theme", "previous", "recent", "change"])
    return moves.groupby("theme", as_index=False)[["previous", "recent", "change"]].mean().sort_values("change", ascending=False)


def against_peers(r: Reading, code: str, org_type: str, themes: list[str]) -> pd.DataFrame:
    """One organisation's share for each theme beside the middle value for others of its type."""
    s = share(r.only(org_type), ["ods_code"], themes)
    pages = r.only(org_type).read.groupby("ods_code").pages.sum()
    peers = s[(s.ods_code != code) & s.ods_code.isin(pages.index[pages >= MIN_PAGES])]
    mine = s[s.ods_code == code].set_index("theme").share
    if mine.empty or peers.empty:
        return pd.DataFrame(columns=["theme", "share", "typical", "gap"])
    out = pd.DataFrame({"share": mine, "typical": peers.groupby("theme").share.median()}).reindex(themes).rename_axis("theme").reset_index()
    out["gap"] = out.share - out.typical
    return out.sort_values("gap", ascending=False).reset_index(drop=True)


def way(now: float, before: float) -> str:
    """Whether a share is up, down or about the same: a small difference is not worth an arrow."""
    if abs(now - before) < max(0.4, 0.07 * before):
        return "same"
    return "up" if now > before else "down"


def times(share: float, typical: float) -> str:
    """A share against the typical one, in words: "2.2x typical"."""
    if typical < 0.1:
        return "rarely mentioned" if share < 0.3 else "others rarely do"
    if share < 0.05 * typical:
        return "hardly mentioned"
    ratio = share / typical
    return "about typical" if 0.8 <= ratio <= 1.25 else f"{ratio:.1f}× typical"


def pct(v: float) -> str:
    """A share as people read it: whole numbers from 10%, one decimal below, and never a misleading 0%."""
    if v == 0:
        return "0%"
    if v < 0.1:
        return "<0.1%"
    return f"{v:.0f}%" if v >= 9.95 else f"{v:.1f}%"


def short(name: str) -> str:
    """An organisation's name without the words every name has, for chart labels."""
    s = re.sub(r"\bNHS (Foundation )?Trust\b|\bNHS\b|\bFoundation Trust\b", "", name)
    s = re.sub(r"\s+", " ", s).strip(" ,")
    return s or name


def trim(snippet: str, term: str, width: int = 170) -> str:
    """The words around a term, cut at whole words."""
    s = re.sub(r"\s+", " ", snippet).strip()
    if s.startswith("…"):  # stored excerpts are cut by length, so the words at the ends may be broken
        s = s.strip("… ").partition(" ")[2] + ("…" if s.endswith("…") else "")
    if s.endswith("…"):
        s = s.strip("… ").rpartition(" ")[0] + " …"
    m = re.search(re.escape(term), s, re.IGNORECASE)
    if len(s) <= 2 * width or not m:
        return s if len(s) <= 2 * width else s[: 2 * width].rsplit(" ", 1)[0] + " …"
    a, b = max(0, m.start() - width), min(len(s), m.end() + width)
    out = s[a:b]
    if a:
        out = "… " + out.split(" ", 1)[-1]
    if b < len(s):
        out = out.rsplit(" ", 1)[0] + " …"
    return out


def clause(snippet: str, term: str, width: int = 170) -> str:
    """The words around a term, from the start of the sentence or bullet point it is in where that is near enough to see."""
    out = trim(snippet, term, width)
    m = re.search(re.escape(term), out, re.IGNORECASE)
    if not m:
        return out
    cut = max(out.rfind(mark, 0, m.start()) for mark in ("•", ". ", "; "))
    return out[cut + 1 :].lstrip(" •.") if cut >= 0 else out


def names(col: pd.Series) -> pd.Series:
    """Short names, unless shortening would make two organisations look the same."""
    s = col.map(short)
    clash = pd.DataFrame({"s": s, "full": col}).groupby("s").full.transform("nunique") > 1
    return s.where(~clash, col)
