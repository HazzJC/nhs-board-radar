"""NHS Board Radar dashboard. Run with: uv run streamlit run dashboard/app.py"""

from __future__ import annotations

import re
from datetime import date, timedelta
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text

from paperscraper import charts, drawing, history, pipeline, registry, schedule, settings, storage, tracking
from paperscraper import search as find
from paperscraper.analyse import load_taxonomy
from paperscraper.db import get_engine, session
from paperscraper.doctypes import BOARD, PUBLICATIONS, load_doctypes
from paperscraper.export import SCORE_SQL, crm_rows, theme_scores
from paperscraper.priority import priorities
from paperscraper.signals import named_directly, signal_colours, signal_labels

STATIC = Path(__file__).parent / "static"
st.set_page_config(page_title="NHS Board Radar", page_icon=str(STATIC / "icon.svg"), layout="wide", initial_sidebar_state="collapsed")
st.logo(str(STATIC / "logo.svg"), size="large")
st.html(STATIC / "app.css")
charts.use()
K = charts.C

ENGINE = get_engine()
TAX = load_taxonomy()
LABEL = {k: t.label for k, t in TAX.themes.items()}
SIGNAL_NAMES = signal_labels(TAX)
KIND_OF = {name: key for key, name in SIGNAL_NAMES.items()}
DOCTYPES = load_doctypes()
PERIODS = {3: "Last 3 months", 6: "Last 6 months", 12: "Last 12 months", 24: "Last 2 years", 0: "All time"}
# Signal labels are coloured by what they are about: a name being followed, an opening, a change, or a pressure.
SIGNAL_COLOURS = signal_colours(TAX)
SIGNAL_COLOUR = dict(zip(SIGNAL_NAMES, SIGNAL_COLOURS))


@st.cache_data(ttl=300)
def q(sql: str, **params) -> pd.DataFrame:
    return pd.read_sql(text(sql), ENGINE, params=params)


@st.cache_data(ttl=300)
def _scores(since: date | None, doc_types: tuple[str, ...]) -> pd.DataFrame:
    df = theme_scores(ENGINE, since, list(doc_types))
    if not df.empty:
        df["theme_label"] = df.theme.map(LABEL).fillna(df.theme)
    return df


@st.cache_data(ttl=300)
def ranking() -> pd.DataFrame:
    return priorities(ENGINE, TAX)


@st.cache_data(ttl=300)
def monthly(doc_types: tuple[str, ...], months: int = 6) -> dict[str, list[int]]:
    """Each organisation's total theme score for each of the last few months, oldest first."""
    df = _scores(date.today() - timedelta(days=31 * months), doc_types)
    if df.empty:
        return {}
    idx = pd.period_range(end=pd.Timestamp.today(), periods=months, freq="M")
    p = df.assign(m=df.meeting_date.dt.to_period("M")).pivot_table(index="ods_code", columns="m", values="score", aggfunc="sum")
    p = p.reindex(columns=idx).fillna(0)
    return {code: [round(float(v)) for v in row] for code, row in zip(p.index, p.values)}


# ----------------------------------------------------------------------------------- filters --
def filters() -> None:
    """One set of filters at the top right, on the pages they apply to."""
    t, m = f_type(), st.session_state.get("f_months", 12)
    now = f"{settings.org_type_label(t) + 's' if t else 'All organisations'}, {PERIODS[m].lower()}"
    sb = st.container(key="filters").popover(now, icon=":material/tune:", key="filters_open")
    types = q("SELECT DISTINCT org_type FROM organisations WHERE status = 'active' ORDER BY 1").org_type.tolist()
    sb.selectbox("Organisation type", ["All"] + types, key="f_type",
                 format_func=lambda t: "All organisations" if t == "All" else settings.org_type_label(t) + "s")
    sb.selectbox("Period", list(PERIODS), index=2, key="f_months", format_func=PERIODS.get)
    have = q("SELECT DISTINCT COALESCE(doc_type, 'board') AS t FROM documents WHERE status = 'analysed'").t.tolist()
    options = ["trend", "all"] + [t for t in DOCTYPES.types if t in have and t != BOARD]
    if len(options) > 2:
        names = {"trend": DOCTYPES.label(BOARD), "all": "All documents"}
        sb.selectbox("Documents counted", options, key="f_docs", format_func=lambda k: names.get(k) or DOCTYPES.label(k))


def f_type() -> str | None:
    t = st.session_state.get("f_type", "All")
    return None if t == "All" else t


def f_since() -> date | None:
    m = st.session_state.get("f_months", 12)
    return date.today() - timedelta(days=round(30.5 * m)) if m else None


def since_iso() -> str:
    return f_since().isoformat() if f_since() else "0000-01-01"


def doc_choice() -> tuple[str, ...]:
    pick = st.session_state.get("f_docs", "trend")
    return tuple(DOCTYPES.trend_keys) if pick == "trend" else (pick,)


def by_type(df: pd.DataFrame, col: str = "org_type") -> pd.DataFrame:
    t = f_type()
    return df[df[col] == t] if t and len(df) else df


def scores(since: date | None = None) -> pd.DataFrame:
    return _scores(since, doc_choice())


def orgs() -> pd.DataFrame:
    return q("SELECT * FROM organisations WHERE status = 'active' ORDER BY name")


def empty_state() -> bool:
    n = q("SELECT COUNT(*) AS n FROM documents WHERE status = 'analysed'").n[0]
    if n == 0:
        st.info("No papers have been collected yet. Go to **Manage**, open the **Run** tab and press **Collect everything now**. "
                "Allow about an hour for the first collection.")
        return True
    return False


# ------------------------------------------------------------------------------ click-through --
def nav() -> int:
    """Counts jumps to an organisation. It is part of widget keys so a selection is used only once."""
    return st.session_state.get("nav", 0)


def open_org(code: str, theme: str | None = None) -> None:
    st.session_state.update(org=code, org_theme=theme, nav=nav() + 1, go_org_view="Evidence" if theme else "Overview")
    st.switch_page(ORG_PAGE)


def _picked(ev, name: str) -> dict | None:
    """The point clicked in a chart, if any."""
    try:
        sel = ev.selection[name]
    except Exception:
        return None
    return sel[0] if isinstance(sel, list) and sel else None


def page_link(url: str | None, page_no: int) -> str:
    return f"{url}#page={page_no}" if url and url.startswith("http") else ""


def _plain(s) -> str:
    """Text that is safe inside a Markdown label."""
    return str(s).replace("[", "(").replace("]", ")").replace("$", "\\$")


# ------------------------------------------------------------------------------------- pieces --
_surface = st.components.v2.component("surface", js=(STATIC / "surface.js").read_text(encoding="utf-8"), isolate_styles=False)


def surface(html: str, key: str) -> str | None:
    """Show HTML whose parts can be clicked, and return the target of the part that was. See tap()."""
    return _surface(data={"html": html}, key=key, on_go_change=lambda: None).go


def tap(target: str, label: str = "") -> str:
    """The attributes that make a piece of HTML clickable. Targets are what follow() understands, or the page's own."""
    return f'data-go="{escape(target)}" role="button" tabindex="0"' + (f' aria-label="{escape(label)}"' if label else "")


def follow(target: str | None) -> None:
    """Go where a click points: org:CODE, org:CODE:theme, theme:KEY or signals:DAYS."""
    kind, _, rest = (target or "").partition(":")
    if kind == "org":
        code, _, theme = rest.partition(":")
        open_org(code, theme or None)
    elif kind == "theme":
        open_theme(rest)
    elif kind == "signals":
        st.session_state.go_sig_days = int(rest)
        st.switch_page(SIGNALS_PAGE)
    elif kind == "worklist":
        st.switch_page(WORK_PAGE)
    elif kind == "map":
        st.switch_page(MAP_PAGE)


def head(title: str, note: str = "") -> None:
    st.html(f"<h1>{escape(title)}</h1>" + (f'<p class="note">{escape(note)}</p>' if note else ""))


def split(name: str, spec, **kw) -> list:
    """Columns that stack when the window is too narrow for them side by side."""
    return st.container(key=f"split_{name}").columns(spec, **{"gap": "small"} | kw)


def tiles(name: str, n: int) -> list:
    return st.container(key=f"tiles_{name}").columns(n)


def card(name: str, **kw):
    """A white panel around Streamlit's own controls."""
    return st.container(key=f"card_{name}", **kw)


def nice(d) -> str:
    if d is None or pd.isna(d):
        return "undated"
    d = pd.to_datetime(d)
    return f"{d.day} {d:%b %Y}"


def day(d) -> str:
    """A recent date, without the year."""
    return f"{pd.to_datetime(d).day} {pd.to_datetime(d):%b}" if isinstance(d, str) and d else "None"


def nth(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def quoted(snippet: str, term: str | None = None, width: int = 170, whole: bool = False) -> str:
    """An excerpt as safe HTML with the words that matched picked out. `whole` starts it at its sentence or bullet point."""
    if term:
        words = (tracking.clause if whole else tracking.trim)(snippet, term, width)
        body = re.sub(re.escape(escape(term)), lambda m: f"<mark>{m.group(0)}</mark>", escape(words), flags=re.IGNORECASE)
    else:  # search results come with the matches between pairs of asterisks
        body = re.sub(r"\*\*(.+?)\*\*", r"<mark>\1</mark>", escape(re.sub(r"\s+", " ", snippet)))
    return f'<blockquote class="quote">{body}</blockquote>'


def page_button(url, page_no, where=st) -> None:
    link = page_link(url, page_no)
    if link:
        where.link_button(f"Page {page_no}", link, icon=":material/open_in_new:", type="tertiary", help="Open the paper at this page")
    else:
        where.caption(f"Page {page_no}")


def read_page(e) -> str:
    """A link to the page a passage came from."""
    link = page_link(e.url, e.page_no)
    return f'<a href="{escape(link)}" target="_blank">Read page {e.page_no}</a>' if link else f"Page {e.page_no}"


def legend(*items: tuple[str, str]) -> str:
    """(colour, what it stands for), in a line."""
    return '<div class="key">' + "".join(f'<span><span class="dot" style="background:{K[c]}"></span>{escape(w)}</span>' for c, w in items) + "</div>"


def how_to_read(mark: str) -> None:
    """The key to the bar-and-tick charts, the same on every page."""
    st.html(f'<div class="key"><span><span class="dot" style="background:{K["main"]}"></span>Share of pages now</span><span><span class="tick"></span>{escape(mark)}</span>'
            f'<span><span class="tri" style="color:{K["up"]}">▲</span>higher</span><span><span class="tri" style="color:{K["down"]}">▼</span>lower</span></div>')


def bar_row(name: str, part: float, figure: str, colour: str, go: str = "", place: int | None = None, under: str = "") -> str:
    """One ranked row: a name, a bar filled to `part` of 100, and the figure."""
    return (f'<div class="row{" ranked" if place else ""}" {tap(go) if go else ""}>' + (f'<span class="place">{place}</span>' if place else "")
            + f'<b>{escape(name)}{f"<small>{escape(under)}</small>" if under else ""}</b><span class="bar"><i style="width:{max(min(part, 100), 0):.1f}%;background:{K[colour]}"></i></span>'
            f'<span class="fig">{escape(figure)}</span></div>')


def share_rows(df: pd.DataFrame, name: str, go, colour="main") -> str:
    """Rows for shares of pages, the largest filling its bar. `go` makes a row's target from it."""
    top = max(float(df.share.max()), 0.1) if len(df) else 1
    return '<div class="rows">' + "".join(bar_row(getattr(r, name), 100 * r.share / top, tracking.pct(r.share), colour(r) if callable(colour) else colour, go(r))
                                          for r in df.itertuples()) + "</div>"


def points(v: float) -> str:
    return f"{v:+.0f}" if abs(v) >= 1 else f"{v:+.1f}"


def swing_rows(df: pd.DataFrame, go) -> str:
    """Changes in the share of pages, in points, each with whose it is and what it is about."""
    return '<div class="rows">' + "".join(
        f'<div class="row figure" {tap(go(r))}><b>{escape(tracking.short(r.organisation))}{f"<small>{escape(r.label)}</small>" if r.label else ""}</b>'
        f'<span class="fig {"up" if r.change > 0 else "down"}">{points(r.change)}</span></div>' for r in df.itertuples()) + "</div>"


WAY_COLOUR = {"up": "up", "down": "down", "same": "same"}
PARTS = {"attention": ("How much it is discussed", "blue"), "momentum": ("Whether that is growing", "green"), "triggers": ("Signals raised", "violet")}


def score_bar(r) -> str:
    """The priority score as a bar out of 100, split into what it is made of."""
    weights = {"attention": 0.4, "momentum": 0.2, "triggers": 0.4} | (TAX.priority.get("weights") or {})
    have = {k: float(getattr(r, k)) for k in PARTS if pd.notna(getattr(r, k))}
    total = sum(weights[k] for k in have) or 1
    said = ", ".join(f"{PARTS[k][0].lower()} {v:.0f}" for k, v in have.items())
    return f'<span class="bar parts" data-tip="Each out of 100: {said}">' + "".join(f'<i style="width:{v * weights[k] / total:.1f}%;background:{K[PARTS[k][1]]}"></i>' for k, v in have.items()) + "</span>"


def move(m) -> str:
    """Places gained or lost since the last weekly summary."""
    if pd.isna(m) or not m:
        return ""
    return f'<span class="move {"up" if m > 0 else "down"}" data-tip="{moved(m).capitalize()} since the last weekly summary">{"▲" if m > 0 else "▼"} {abs(int(m))}</span>'


def arrive(key: str) -> None:
    """Apply the view a click asked for. It has to wait for the next run: a control already on screen cannot be changed."""
    if f"go_{key}" in st.session_state:
        st.session_state[key] = st.session_state.pop(f"go_{key}")


def open_theme(theme: str) -> None:
    st.session_state.update(org_theme=theme, go_theme_view="One theme", nav=nav() + 1)
    st.switch_page(THEMES_PAGE)


def key_to(quiet: str, main: str) -> None:
    """What the grey and the blue lines in the charts below stand for."""
    st.html(legend(("quiet", quiet), ("main", main)))


def chart(c, key: str, name: str | None = None, width="stretch") -> dict | None:
    """Draw a chart; with `name`, return what was clicked in it."""
    if not name:
        st.altair_chart(c, width=width, theme=None, key=key)
        return None
    return _picked(st.altair_chart(c, width="stretch", theme=None, on_select="rerun", key=f"{key}_{nav()}"), name)


@st.cache_data(ttl=300)
def _reading(doc_types: tuple[str, ...]) -> tracking.Reading:
    return tracking.reading(ENGINE, list(doc_types))


def reading() -> tracking.Reading:
    return _reading(doc_choice())


@st.cache_data(ttl=300)
def _shifts(doc_types: tuple[str, ...]) -> pd.DataFrame:
    m = tracking.shifts(_reading(doc_types), list(LABEL))
    return m.assign(label=m.theme.map(LABEL))


def shifts() -> pd.DataFrame:
    return by_type(_shifts(doc_choice()))


@st.cache_data(ttl=300)
def _each_share(doc_types: tuple[str, ...], since: date | None) -> pd.DataFrame:
    s = tracking.share(_reading(doc_types).only(None, since), ["ods_code"], list(LABEL))
    return s.assign(label=s.theme.map(LABEL))


def each_share() -> pd.DataFrame:
    """Every organisation's share of pages on every theme, in the period."""
    return _each_share(doc_choice(), f_since())


@st.cache_data(ttl=300)
def week(days: int) -> dict:
    """What is new, and the ranking with the places each organisation has moved."""
    from paperscraper.digest import changes

    return changes(ENGINE, TAX, days)


def standings() -> pd.DataFrame:
    """The ranking, best first, with each organisation's place in it."""
    r = by_type(week(7)["ranked"]).reset_index(drop=True)
    return r.assign(place=r.index + 1)


@st.cache_data(ttl=300)
def evidence() -> pd.DataFrame:
    """The passages behind the signals, strongest first."""
    return q(f"""SELECT s.ods_code, s.signal_type, s.score, s.meeting_date, m.term, m.theme, m.snippet, m.page_no, d.url, d.title
                 FROM signals s JOIN mentions m ON m.document_id = s.document_id JOIN documents d ON d.id = s.document_id
                 WHERE s.key IN (m.document_id || ':' || m.page_no, m.document_id || ':' || m.page_no || ':' || m.term) AND INSTR(s.title, m.term) > 0
                 ORDER BY s.score DESC, {SCORE_SQL} DESC, s.meeting_date DESC""").drop_duplicates(["ods_code", "url", "page_no"])


def reasons(why) -> list[tuple[str | None, str]]:
    """The ranking's reasons as (kind of signal, text), without the kind repeated at the start of the text."""
    out = []
    for w in (w.strip() for w in str(why).split(" | ")):
        kind, _, rest = w.partition(": ")
        if kind in KIND_OF and rest:
            rest = rest.removeprefix(kind).strip()
            if rest.lower().endswith(f": {kind.lower()}"):
                rest = rest[: -len(kind) - 2]
            out.append((KIND_OF[kind], rest[:1].upper() + rest[1:]))
        elif w:
            out.append((None, w))
    return out


def chip(kind: str) -> str:
    return f'<span class="chip {SIGNAL_COLOUR.get(kind, "orange")}">{escape(SIGNAL_NAMES.get(kind, kind))}</span>'


def reason_list(why, limit: int | None = None) -> str:
    """The reasons as HTML, one to a line, each after a label for its kind."""
    return "".join(f'<div class="why">{chip(kind) if kind else ""}{escape(words)}</div>' for kind, words in reasons(why)[:limit])


def moved(m) -> str:
    return "" if pd.isna(m) or not m else f"{'up' if m > 0 else 'down'} {abs(int(m))} place{'s' if abs(m) != 1 else ''}"


def clickable(view: pd.DataFrame, codes: pd.Series, key: str, themes: pd.Series | None = None, **kw) -> None:
    """A table whose rows open the organisation they belong to."""
    ev = st.dataframe(view, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                      key=f"{key}_{nav()}", **kw)
    rows = ev.selection.rows
    if rows:
        theme = themes.iloc[rows[0]] if themes is not None else None
        open_org(codes.iloc[rows[0]], theme if isinstance(theme, str) else None)


def excerpt_cards(df: pd.DataFrame, key: str, limit: int = 30, show_org: bool = True) -> None:
    """One card per passage: who and when, the words themselves, and a button that opens the page."""
    for i, r in enumerate(df.head(limit).itertuples()):
        term, money = getattr(r, "term", None), getattr(r, "money", None)
        with card(f"ex_{re.sub(r'[^A-Za-z0-9]+', '_', key)}_{i}", gap="small"):
            a, b = st.columns([4, 1], vertical_alignment="center")
            if show_org:
                if a.button(r.organisation, key=f"{key}_{nav()}_{i}", type="tertiary", help="Open this organisation"):
                    open_org(r.ods_code, getattr(r, "theme", None))
            else:
                a.markdown(f"**{_plain(r.title)}**")
            page_button(r.url, r.page_no, b)
            st.html(quoted(str(r.snippet), term, 240))
            bits = [nice(r.meeting_date)] + ([_plain(str(r.title)[:90])] if show_org else [])
            if term:
                bits.append(f"“{_plain(term)}”" + (f" ×{r.count}" if r.count > 1 else ""))
            if pd.notna(money) and money:
                bits.append(f"figures nearby: {_plain(money)[:80]}")
            st.caption(" · ".join(bits))
    if len(df) > limit:
        st.caption(f"Showing {limit} of {len(df)}. Narrow the filters to see the rest.")


# ----------------------------------------------------------------------------------- signals --
def signals_frame(code: str | None = None) -> pd.DataFrame:
    return q("""SELECT s.ods_code, o.org_type, s.signal_type, o.name AS organisation, s.meeting_date, s.title, s.detail,
                       s.score, s.created, d.url
                FROM signals s JOIN organisations o ON o.ods_code = s.ods_code
                LEFT JOIN documents d ON d.id = s.document_id
                WHERE (:code IS NULL OR s.ods_code = :code)
                ORDER BY s.score DESC, s.meeting_date DESC""", code=code)


def collapse(df: pd.DataFrame) -> pd.DataFrame:
    """The same flag raised on several pages of one paper becomes one row with a page count."""
    if df.empty or "pages" in df:
        return df
    keys = ["ods_code", "organisation", "signal_type", "title", "meeting_date", "url"]
    out = df.fillna({"meeting_date": "", "url": ""}).groupby(keys, sort=False).agg(
        detail=("detail", "first"), created=("created", "min"), pages=("title", "size")).reset_index()
    return out.replace({"meeting_date": {"": None}, "url": {"": None}})


def signal_chip() -> object:
    return st.column_config.MultiselectColumn("Kind", options=list(SIGNAL_NAMES.values()), color=SIGNAL_COLOURS, width=155)


# ------------------------------------------------------------------------------------- pages --
def passage(code: str, why):
    """The strongest passage that bears out the reasons given first for an organisation, if there is one."""
    shown = [k for k, _ in reasons(why)[:2] if k]
    ev = evidence()
    mine = ev[(ev.ods_code == code) & ev.signal_type.isin(shown)]
    return mine.sort_values("signal_type", key=lambda c: c.map(shown.index), kind="stable").iloc[0] if len(mine) else None


def this_week():
    from paperscraper.digest import grouped_signals, render

    if empty_state():
        return
    days = st.session_state.get("week_days", 7)
    c = week(days)
    kinds = orgs().set_index("ods_code").org_type
    ranked, docs, sig = standings(), c["new_docs"], grouped_signals(c["new_signals"])
    if f_type():
        docs, sig = (d[d.ods_code.map(kinds) == f_type()] for d in (docs, sig))
    papers, froms = int(docs.documents.sum()) if len(docs) else 0, docs.ods_code.nunique() if len(docs) else 0
    head("This week", f"{papers:,} new papers from {froms} organisations in the last {days} days, and what stands out in them.")
    with session() as s:
        late = schedule.days_overdue(s)
    parts = [f'<div class="notice">The last full collection was {late} days ago. Go to Manage, then Run, to collect newer papers.</div>'] if late else []
    mv = shifts()
    parts += ['<div class="grid">', lead_card(ranked), map_card(), growing_card(mv), new_card(sig, days), next_card(ranked), *topic_cards(mv), "</div>"]
    hit = surface("".join(parts), "home")
    if hit and hit.startswith("days:"):
        st.session_state.week_days = int(hit[5:])
        st.rerun()
    follow(hit)

    if len(mv):
        with st.expander("Every change as a table"):
            t = mv[["organisation", "label", "previous", "recent", "change"]].round(1)
            st.dataframe(t.rename(columns={"organisation": "Organisation", "label": "Theme", "previous": "3 months before (%)", "recent": "Last 3 months (%)",
                                           "change": "Change (points)"}), hide_index=True, width="stretch")
    with st.expander("Weekly digest", icon=":material/article:"):
        body = render(c, TAX)
        st.download_button("Download as Markdown", body.encode(), file_name=f"digest-{date.today().isoformat()}.md", mime="text/markdown")
        st.markdown(body)
    if len(c["broken"]):
        st.caption(f"{len(c['broken'])} listing pages are not working. **Coverage and health** says which.")


def lead_card(ranked: pd.DataFrame) -> str:
    """The organisation to look at first, in its own words where there are some."""
    if ranked.empty:
        return '<div class="card s7 fill-blue"><h2>No organisations to rank yet</h2></div>'
    r = next(ranked.itertuples())
    e = passage(r.ods_code, r.why)
    words = f'<div class="words">{quoted(e.snippet, e.term, 120, whole=True)}<div class="go">{read_page(e)}</div></div>' if e is not None else f'<div class="words">{reason_list(r.why, 2)}</div>'
    return (f'<div class="card s7 fill-blue hero" {tap(f"org:{r.ods_code}")}><div><div class="sub">Look at this one first</div><h2>{escape(r.organisation)}</h2>{words}</div>'
            f'<div style="text-align:right"><div class="num">{r.score:.0f}</div><div class="sub">out of 100</div></div></div>')


def map_card() -> str:
    vals = standings_all().set_index("ods_code").score
    return (f'<div class="card s5 tall"><h2>Who to look at first, by area</h2><div class="sub">Integrated care boards. Darker is a higher score.</div>'
            f'<div style="max-width:460px;margin:auto">{england(vals, lambda v: f"priority score {v:.0f}", lambda v: f"{v:.0f}", lambda code: f"org:{code}")}</div>'
            f'<span class="more" {tap("map")}>Open the map</span></div>')


def growing_card(mv: pd.DataFrame) -> str:
    """The theme boards are writing about most more than they were."""
    if mv.empty:
        return ('<div class="card s4 half fill-teal"><h2>Growing fastest</h2><p>Not enough history yet. This needs organisations with at least 100 pages in each of the last '
                "two three-month periods.</p></div>")
    o = tracking.overall(mv).assign(way=lambda d: [tracking.way(a, b) for a, b in zip(d.recent, d.previous)])
    up = o[o.way == "up"].sort_values("change", ascending=False)
    if up.empty:
        t = o.sort_values("recent", ascending=False).iloc[0]
        title, num, unit = "Most discussed", tracking.pct(t.recent), "of pages"
    else:
        t = up.iloc[0]
        title, num, unit = "Growing fastest", f"{t.change:+.1f}", "points"
    qs = tracking.quarters(reading().only(f_type()), [t.theme]).sort_values("quarter")
    return (f'<div class="card s4 half fill-teal" {tap(f"theme:{t.theme}")}><h2>{title}</h2><div><span class="num mid">{num}</span> <b>{unit}</b></div>'
            f'<b style="font-size:1.12rem">{escape(LABEL[t.theme])}</b><div class="sub">{tracking.pct(t.previous)} to {tracking.pct(t.recent)} of pages in three months</div>'
            f'<div class="bleed">{drawing.spark(qs.share.tolist(), "#04231e", ring="#00b295", line=4, height=92)}</div></div>')


def new_card(sig: pd.DataFrame, days: int) -> str:
    n = sig.ods_code.nunique() if len(sig) else 0
    named = int(sig.signal_type.isin(named_directly(TAX)).sum()) if len(sig) else 0
    pills = "".join(f'<span class="pill{" on" if d == days else ""}" {tap(f"days:{d}")}>{d} days</span>' for d in (7, 14, 30))
    return (f'<div class="card s3 half fill-yellow"><h2>New signals</h2><div class="num">{len(sig):,}</div><b>at {n} organisation{"s" if n != 1 else ""}, in the last</b>'
            f'<div class="pills" style="margin:0.45rem 0 0.6rem">{pills}</div>' + (f"<div>{named} name{'s' if named == 1 else ''} something you follow</div>" if named else "")
            + f'<span class="more" {tap(f"signals:{days}")}>See them</span></div>')


FAMILY = {"violet": "Names you follow", "green": "Openings", "blue": "Changes", "orange": "Pressures"}


def family(why) -> str:
    """The colour of the first reason given for an organisation."""
    return next((SIGNAL_COLOUR.get(k, "orange") for k, _ in reasons(why) if k), "quiet")


def next_card(ranked: pd.DataFrame) -> str:
    rest = ranked.iloc[1:11].assign(colour=lambda d: d.why.map(family))
    rows = "".join(bar_row(tracking.short(r.organisation), r.score, f"{r.score:.0f}", r.colour, f"org:{r.ods_code}", r.place) for r in rest.itertuples())
    return (f'<div class="card s5"><h2>Next in line</h2>{legend(*((c, w) for c, w in FAMILY.items() if c in set(rest.colour)))}<div class="rows">{rows}</div>'
            f'<span class="more" {tap("worklist")}>See all {len(ranked)}</span></div>')


def topic_cards(mv: pd.DataFrame) -> list[str]:
    if mv.empty:
        s = tracking.share(reading().only(f_type(), f_since()), [], list(LABEL)).assign(label=lambda d: d.theme.map(LABEL)).sort_values("share", ascending=False).head(9)
        return [f'<div class="card s7"><h2>What boards are writing about</h2><div class="sub">Share of pages</div>{share_rows(s, "label", lambda r: f"theme:{r.theme}")}</div>']
    o = tracking.overall(mv).sort_values("recent", ascending=False).head(9)
    o = o.assign(share=o.recent, label=o.theme.map(LABEL), way=[tracking.way(a, b) for a, b in zip(o.recent, o.previous)])
    some = lambda d: d[d.groupby("theme").cumcount() < 2].head(3)  # no theme takes over the list
    big = pd.concat([some(mv[mv.change > 0]), some(mv[mv.change < 0].iloc[::-1])])
    return [f'<div class="card s4"><h2>What boards are writing about</h2>{legend(("up", "Rising"), ("same", "Steady"), ("down", "Falling"))}'
            f'<div style="--bar:84px">{share_rows(o, "label", lambda r: f"theme:{r.theme}", lambda r: WAY_COLOUR[r.way])}</div></div>',
            f'<div class="card s3 fill-peach"><h2>Biggest swings</h2><div class="sub">Change in three months, in points: +10 is ten more pages in every hundred</div>'
            f'{swing_rows(big, lambda r: f"org:{r.ods_code}:{r.theme}")}</div>']


# ---------------------------------------------------------------------------------- worklist --
def brief(r, theme: str | None = None) -> str:
    """One organisation in short: where it stands, why, what it said and what it writes about."""
    same = standings_all()
    same = same[same.org_type == r.org_type].reset_index(drop=True)
    place = int(same.index[same.ods_code == r.ods_code][0]) + 1
    kind = settings.org_type_label(r.org_type)
    area = home_area(r.ods_code)
    e = passage(r.ods_code, r.why)
    s = each_share()
    s = s[(s.ods_code == r.ods_code) & (s.share > 0)].sort_values("share", ascending=False)
    top = s.head(5)
    if theme and theme not in set(top.theme):
        top = pd.concat([top.head(4), s[s.theme == theme]])
    colour = {k: float(getattr(r, k)) for k in PARTS if pd.notna(getattr(r, k))}
    paper = latest_paper(r.ods_code)
    out = [f'<div class="brief"><h2>{escape(r.organisation)}</h2><div class="sub">{escape(kind)}{f" in {escape(area)}" if area else ""}</div>',
           f'<div class="trio"><div><b>{r.score:.0f}</b>out of 100</div><div><b>{nth(place)}</b>of {len(same)}{f", {moved(r.moved)}" if moved(r.moved) else ""}</div><div><b>{day(r.latest)}</b>latest paper</div></div>',
           f'<div class="actions"><span class="button" {tap(f"org:{r.ods_code}:{theme or ""}".rstrip(":"))}>{"Read the passages" if theme else "Open full briefing"}</span>'
           + (f'<a class="button quiet" href="{escape(paper)}" target="_blank">Latest paper</a>' if paper else "") + "</div>",
           f"<h3>Why now</h3>{reason_list(r.why, 3) or 'Nothing stands out yet.'}"]
    if e is not None:
        out.append(f'<h3>What they wrote</h3><div class="words-box">{quoted(e.snippet, e.term, 120, whole=True)}<div class="meta">{chip(e.signal_type)}{nice(e.meeting_date)} &nbsp;{read_page(e)}</div></div>')
    if len(top):
        out.append(f'<h3>What it writes about</h3>{share_rows(top, "label", lambda t: f"org:{r.ods_code}:{t.theme}")}')
    out.append('<h3>What the score is made of</h3><div class="rows">' + "".join(bar_row(PARTS[k][0], v, f"{v:.0f}", PARTS[k][1]) for k, v in colour.items()) + "</div></div>")
    return "".join(out)


@st.cache_data(ttl=300)
def _latest_papers() -> dict[str, str]:
    d = q("""SELECT ods_code, url FROM documents WHERE status = 'analysed' AND COALESCE(doc_type, 'board') = 'board' AND meeting_date IS NOT NULL
             ORDER BY meeting_date DESC, page_count DESC""").drop_duplicates("ods_code")
    return dict(zip(d.ods_code, d.url))


def latest_paper(code: str) -> str:
    return page_link(_latest_papers().get(code), 1)


def home_area(code: str) -> str:
    """The integrated care board a trust sits in."""
    o = orgs().set_index("ods_code")
    return o.icb_name[code] if code in o.index and isinstance(o.icb_name[code], str) else ""


def standings_all() -> pd.DataFrame:
    return week(7)["ranked"]


def worklist():
    if empty_state():
        return
    from paperscraper.digest import grouped_signals

    c = week(7)
    head("Worklist", f"Who to look at first. {int(c['new_docs'].documents.sum()) if len(c['new_docs']) else 0:,} new papers and {len(grouped_signals(c['new_signals']))} new signals in the last 7 days.")
    _worklist()


SORTS = {"score": ("Score", False), "organisation": ("Organisation", True), "moved": ("Move", False), "latest": ("Paper", False)}


@st.fragment
def _worklist() -> None:
    c, ranked, state = week(7), standings(), st.session_state
    sig = signals_frame()
    sig = sig[sig.ods_code.isin(ranked.ods_code)]
    if f_since():
        when = pd.to_datetime(sig.meeting_date)
        sig = sig[when.isna() | (when >= pd.Timestamp(f_since()))]
    fresh = set(c["new_signals"].ods_code if len(c["new_signals"]) else []) | set(c["new_docs"].ods_code if len(c["new_docs"]) else [])
    views = {"all": ("All", ranked.ods_code)}
    kinds = ranked.org_type.unique()
    if len(kinds) > 1:
        views |= {f"type:{t}": (settings.org_type_label(t) + "s", ranked.ods_code[ranked.org_type == t]) for t in sorted(kinds, reverse=True)}
    views |= {"new": ("New this week", ranked.ods_code[ranked.ods_code.isin(fresh)]), "up": ("Climbing", ranked.ods_code[ranked.moved.fillna(0) >= 3])}
    view = state.get("work_view", "all") if state.get("work_view", "all") in views else "all"
    sort = state.get("work_sort", "score")
    a, b = split("workfind", [8, 4])
    words = a.text_input("Find an organisation", placeholder="Find an organisation", icon=":material/search:", label_visibility="collapsed", key="work_find")
    at = {k: ranked.ods_code[ranked.ods_code.isin(sig.ods_code[sig.signal_type == k])] for k in SIGNAL_NAMES if (sig.signal_type == k).any()}
    want = b.selectbox("Signal", ["", *at], format_func=lambda k: f"{SIGNAL_NAMES[k]} ({len(at[k])})" if k else "Any signal", label_visibility="collapsed", key="work_kind")
    pills = "".join(f'<span class="pill{" on" if v == view else ""}" {tap(f"view:{v}")}>{escape(name)}<em>{len(codes)}</em></span>' for v, (name, codes) in views.items() if len(codes))
    hit = surface(f'<div class="pills">{pills}</div>', "workviews")

    show = ranked[ranked.ods_code.isin(views[view][1]) & (ranked.ods_code.isin(at[want]) if want else True)]
    if words:
        show = show[show.organisation.str.contains(words.strip(), case=False, regex=False)]
    if sort != "score":
        show = show.sort_values(sort, ascending=SORTS[sort][1], na_position="last", kind="stable")
    chosen = state.get("sel") if state.get("sel") in set(show.ods_code) else (show.ods_code.iloc[0] if len(show) else None)
    a, b = split("work", [8, 4])
    with a:
        titles = "".join(f'<span class="{"on" if k == sort else ""}" {tap(f"sort:{k}", f"Sort by {name.lower()}")}>{name}{" ↓" if k == sort else ""}</span>' if k else f"<span>{name}</span>" for k, name in (
            ("", "#"), ("organisation", "Organisation"), ("score", "Score"), ("", "Why it is here"), ("moved", "Move"), ("latest", "Paper")))
        rows = "".join(work_line(r, r.ods_code == chosen) for r in show.itertuples()) or '<div class="line" style="display:block">No organisation matches.</div>'
        hit = surface(f'<div class="card table panel" data-keep="{escape(f"{view}{sort}{words}{want}")}" style="padding:0;--above:18.3rem"><div class="line head">{titles}</div>{rows}</div>', "worklist") or hit
    kind, _, rest = (hit or "").partition(":")
    if kind in ("view", "sort", "sel"):
        state[{"view": "work_view", "sort": "work_sort", "sel": "sel"}[kind]] = rest
        st.rerun(scope="fragment")
    with b:
        if chosen:
            r = next(ranked[ranked.ods_code == chosen].itertuples())
            follow(surface(f'<div class="card panel" data-keep="{chosen}" style="--above:18.3rem">{brief(r)}</div>', "workbrief"))
    with st.expander("View as a table"):
        full_ranking(show)


def work_line(r, on: bool) -> str:
    kinds = [k for k, _ in reasons(r.why) if k][:2]
    return (f'<div class="line{" on" if on else ""}" {tap(f"sel:{r.ods_code}")}><span class="place">{r.place}</span><div><b>{escape(tracking.short(r.organisation))}</b>'
            f'<small>{escape(settings.org_type_label(r.org_type))}</small></div><span class="sum"><span style="width:1.5rem">{r.score:.0f}</span>{score_bar(r)}</span>'
            f'<span class="chips">{"".join(chip(k) for k in kinds) or "<small>Nothing raised</small>"}</span><span>{move(r.moved)}</span><span class="when">{day(r.latest)}</span></div>')


def lower_first(s: str) -> str:
    return s if s[:2].isupper() else s[:1].lower() + s[1:]


def compared(df: pd.DataFrame, now: str, was: str, note) -> pd.DataFrame:
    """Rows for charts.compare: `note` puts the difference in words."""
    ways = [tracking.way(a, b) for a, b in zip(df[now], df[was])]
    return pd.DataFrame({"theme": df.theme, "label": df.theme.map(LABEL), "share": df[now], "before": df[was], "way": ways,
                         "note": ["steady" if w == "same" and note(a, b).endswith("points") else note(a, b) for w, a, b in zip(ways, df[now], df[was])]})


def full_ranking(show: pd.DataFrame) -> None:
    st.caption("Tick a row to open that organisation. The score blends what the board discusses (attention), how that is changing (momentum) and the signals "
               "raised (triggers), each as a position from 0 to 100 among organisations of the same type.")
    trend = monthly(doc_choice())
    view = pd.DataFrame({
        "Rank": show["rank"], "Organisation": show.organisation, "Score": show.score,
        "Move": show.moved.map(lambda m: "" if pd.isna(m) else ("=" if m == 0 else f"{'▲' if m > 0 else '▼'} {abs(int(m))}")),
        "Why": show.why.str.split(" | ", regex=False).str[0], "Last 6 months": show.ods_code.map(lambda code: trend.get(code, [])),
        "Latest paper": pd.to_datetime(show.latest), "Attention": show.attention, "Momentum": show.momentum, "Triggers": show.triggers})
    num = lambda h=None: st.column_config.NumberColumn(width="small", format="%d", help=h)
    clickable(view, show.ods_code, "prio", height=560, column_config={
        "Rank": num(), "Organisation": st.column_config.TextColumn(width="medium"),
        "Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d", width="small"),
        "Move": st.column_config.TextColumn(width="small", help="Places moved since the previous weekly summary"),
        "Why": st.column_config.TextColumn(width="large"), "Attention": num(), "Triggers": num(),
        "Momentum": num("Blank until there are at least two meetings in the last six months and two in the six before"),
        "Latest paper": st.column_config.DateColumn(format="D MMM YYYY", width=105),
        "Last 6 months": st.column_config.BarChartColumn(y_min=0, help="Theme score in board papers, month by month", width="small")})


def signal_picker(df: pd.DataFrame, key: str, height: int, detail: bool = False, buttons: bool = True) -> None:
    """Signals as a table, with one button per kind to narrow them."""
    df = collapse(df)
    counts = df.signal_type.value_counts()
    order = [k for k in SIGNAL_NAMES if k in counts] + [k for k in counts.index if k not in SIGNAL_NAMES]
    pick = None
    if buttons and len(order) > 1:
        pick = st.pills("Kind of signal", order, selection_mode="multi", format_func=lambda s: f"{SIGNAL_NAMES.get(s, s)}  {counts[s]}",
                        key=f"{key}_kinds", label_visibility="collapsed")
    if pick:
        df = df[df.signal_type.isin(pick)]
    df = df.head(500).reset_index(drop=True)
    view = pd.DataFrame({"Kind": [[SIGNAL_NAMES.get(s, s)] for s in df.signal_type], "Organisation": df.organisation, "What was found": df.title,
                         "Meeting": pd.to_datetime(df.meeting_date), "Pages": df.pages, "Paper": df.url})
    if detail:
        view["Detail"] = df.detail
    clickable(view, df.ods_code, key, height=min(height, 36 * (len(view) + 1) + 4), column_config={
        "Kind": signal_chip(), "Organisation": st.column_config.TextColumn(width=240), "What was found": st.column_config.TextColumn(width=310),
        "Meeting": st.column_config.DateColumn(format="D MMM YYYY", width=105, help="Meeting date, or the end of the period for a published figure"),
        "Pages": st.column_config.NumberColumn(width=60, help="Pages of the paper that raised it"),
        "Paper": st.column_config.LinkColumn(display_text="Open", width=65), "Detail": st.column_config.TextColumn(width=420)})


ORG_VIEWS = ["Overview", "Over time", "Evidence", "Signals", "Published figures", "Documents"]


def organisation():
    if empty_state():
        return
    o = orgs()
    have = set(q("SELECT DISTINCT ods_code FROM documents WHERE status='analysed'").ods_code)
    o = o[o.ods_code.isin(have)]
    ranked = ranking()
    codes, name_of = o.ods_code.tolist(), dict(zip(o.ods_code, o.name))
    cur = st.session_state.get("org") or st.query_params.get("org")
    if cur not in codes:
        top_ranked = ranked[ranked.ods_code.isin(codes)]
        cur = top_ranked.ods_code.iloc[0] if len(top_ranked) else codes[0]
    code = st.session_state.get(f"org_pick_{nav()}", cur)
    st.session_state["org"] = code
    org = o[o.ods_code == code].iloc[0]
    docs = q("""SELECT meeting_date, COALESCE(doc_type, 'board') AS doc_type, kind, title, page_count, ocr_pages, url, path, original_removed FROM documents
                WHERE ods_code = :c AND status = 'analysed' ORDER BY meeting_date DESC""", c=code)
    board = docs[(docs.doc_type == BOARD) & docs.meeting_date.notna()].sort_values(["meeting_date", "page_count"], ascending=False)
    sig = signals_frame(code)
    new_sig = int((pd.to_datetime(sig.created) >= pd.Timestamp.now() - pd.Timedelta(days=7)).sum()) if len(sig) else 0
    r = ranked[ranked.ods_code == code]
    same = ranked[ranked.org_type == org.org_type].reset_index(drop=True)
    place = int(same.index[same.ods_code == code][0]) + 1 if len(r) else None
    kind = settings.org_type_label(org.org_type).lower() + "s"
    st.columns([2, 3])[0].selectbox("Organisation", codes, index=codes.index(cur), format_func=name_of.get, key=f"org_pick_{nav()}", label_visibility="collapsed")
    with st.container(key="hero_org", gap="small"):
        st.html(f"<h1>{escape(org['name'])}</h1>")
        where = [settings.org_type_label(org.org_type), org.icb_name if isinstance(org.icb_name, str) else "", f"code {org.ods_code}"]
        st.html(f'<p class="note">{escape(" · ".join(w for w in where if w))}'
                + (f' · <a href="{escape(org.website)}" target="_blank">website</a>' if isinstance(org.website, str) and org.website else "") + "</p>")
        latest = board.iloc[0] if len(board) else None
        stats = [(f"{place} of {len(same)}" if place else "Not ranked", f"in priority among {kind}"),
                 (f"{r.score.iloc[0]:.0f}" if place else "–", "priority score out of 100"),
                 (nice(latest.meeting_date) if latest is not None else "None", f"latest board paper, {int(latest.page_count or 0)} pages" if latest is not None else "no dated board paper yet"),
                 (f"{len(collapse(sig))}", f"signals, {new_sig} new this week" if new_sig else "signals, none new this week")]
        st.html('<div class="stats">' + "".join(f"<div><b>{escape(n)}</b>{escape(w)}</div>" for n, w in stats) + "</div>")

    arrive("org_view")
    view = st.segmented_control("View", ORG_VIEWS, default="Overview", key="org_view", label_visibility="collapsed") or "Overview"
    if view == "Overview":
        org_overview(code, org.org_type, r.why.iloc[0] if place else "", board, kind)
    elif view == "Over time":
        org_over_time(code, sig)
    elif view == "Evidence":
        org_evidence(code, docs)
    elif view == "Signals":
        if sig.empty:
            st.info("No signals have been raised for this organisation.")
        else:
            signal_picker(sig, f"orgsig_{code}", 620, detail=True)
    elif view == "Published figures":
        published_figures(code, org.org_type)
    else:
        org_documents(docs)


def org_overview(code: str, org_type: str, why: str, board: pd.DataFrame, kind: str) -> None:
    a, b = split("overview", [5, 6])
    with a:
        with card("why"):
            st.markdown("**Why now**")
            st.html(reason_list(why) or "Nothing stands out yet.")
            if len(board) and page_link(board.url.iloc[0], 1):
                st.link_button("Open the latest board paper", board.url.iloc[0], icon=":material/open_in_new:")
        with card("words"):
            st.markdown("**In their own words**")
            ev = evidence()
            ev = ev[ev.ods_code == code].drop_duplicates("term").head(3)
            for e in ev.itertuples():
                link = page_link(e.url, e.page_no)
                st.html(quoted(e.snippet, e.term, 150) + f'<div class="meta">{chip(e.signal_type)}{nice(e.meeting_date)}'
                        + (f' · <a href="{escape(link)}" target="_blank">read page {e.page_no}</a>' if link else f" · page {e.page_no}") + "</div>")
            if ev.empty:
                st.caption("No passages behind the signals yet. **Evidence** has every excerpt by theme.")
    with b, card("peers"):
        st.markdown(f"**What it writes about, against other {kind}**")
        gap = tracking.against_peers(reading().only(None, f_since()), code, org_type, list(LABEL))
        if gap.empty:
            st.info("Not enough pages in this period to compare.")
            return
        how_to_read(f"The middle of all {kind}")
        gap = gap.sort_values("share", ascending=False)
        rows = compared(gap, "share", "typical", tracking.times)
        rows["way"] = ["same" if n in ("about typical", "rarely mentioned") else w for n, w in zip(rows.note, rows.way)]
        hit = chart(charts.compare(rows, ["theme"], "Typical"), f"peers_{code}", "row")
        st.caption(f"Share of pages, {period_words()}. Click a bar to read the passages.")
        if hit and hit.get("theme"):
            open_org(code, hit["theme"])


def org_over_time(code: str, sig: pd.DataFrame) -> None:
    r = reading().only(None, f_since())
    mine = tracking.Reading(r.read[r.read.ods_code == code], r.hits[r.hits.ods_code == code])
    if mine.read.empty:
        st.info("No dated board papers in this period. Choose a longer period in the filters.")
        return
    s = tracking.share(mine, ["meeting_date"], list(LABEL))
    s["label"] = s.theme.map(LABEL)
    order = s.groupby("label").share.mean().sort_values(ascending=False)
    order = order[order > 0].index.tolist()
    flags = collapse(sig).assign(meeting_date=lambda d: pd.to_datetime(d.meeting_date)) if len(sig) else pd.DataFrame(columns=["meeting_date", "title"])
    flags = flags[flags.meeting_date.isin(mine.read.meeting_date)].groupby("meeting_date").agg(
        n=("title", "size"), what=("title", lambda t: "; ".join(list(dict.fromkeys(t))[:4]))).reset_index()
    held = sorted(mine.read.meeting_date.unique())
    few = len(held) <= 5
    a, b = split("time", [6, 5]) if few and len(held) > 1 else (st.container(), None)
    with a, card("strip", height="stretch"):
        st.markdown("**Every meeting**")
        chart(charts.strip(s[s.label.isin(order)], order, flags), f"strip_{code}")
        st.caption("Share of each meeting's pages that mention a theme: darker means more. Orange circles count the signals raised.")
    if b is not None:
        with b, card("lasttwo", height="stretch"):
            st.markdown("**The latest meeting against the one before**")
            how_to_read(nice(held[-2]))
            two = s[s.label.isin(order)].pivot_table(index="theme", columns="meeting_date", values="share").reset_index()
            rows = compared(two.sort_values(held[-1], ascending=False), held[-1], held[-2], lambda now, was: f"{now - was:+.1f} points")
            hit = chart(charts.compare(rows, ["theme"], nice(held[-2])), f"lasttwo_{code}", "row")
            st.caption("Click a bar to read the passages.")
            if hit and hit.get("theme"):
                open_org(code, hit["theme"])
    thin = mine.read[mine.read.pages < 30]
    if len(thin):
        st.caption("Read with care: only a few pages are held for " + ", ".join(nice(d) for d in thin.meeting_date.tail(5)) + ".")
    days = q("SELECT day, rank, score FROM priority_history WHERE ods_code = :c ORDER BY day", c=code)
    if len(days) >= 3:
        st.subheader("Priority score, week by week")
        st.line_chart(days.assign(day=pd.to_datetime(days.day)).set_index("day").score, height=200)
    with st.expander("View as a table"):
        st.dataframe(s.pivot_table(index="meeting_date", columns="label", values="share").round(1).sort_index(ascending=False), width="stretch",
                     column_config={"_index": st.column_config.DateColumn("Meeting", format="D MMM YYYY")})


def org_evidence(code: str, docs: pd.DataFrame) -> None:
    df = scores(f_since())
    top = df[df.ods_code == code].groupby("theme").score.sum().sort_values(ascending=False)
    if top.empty:
        st.caption("No dated mentions in this period. Choose a longer period in the filters.")
        return
    here = [t for t in top.index if t in LABEL]
    want = st.session_state.get("org_theme")
    theme = st.pills("Theme", here, default=want if want in here else here[0], format_func=LABEL.get, key=f"ex_theme_{code}_{nav()}", label_visibility="collapsed") or here[0]
    meeting = st.columns([1, 2])[0].selectbox("Meeting", ["All meetings"] + docs.meeting_date.dropna().astype(str).unique().tolist(),
                                              format_func=lambda m: m if m == "All meetings" else nice(m), key=f"ex_meet_{code}")
    ex = q(f"""SELECT m.ods_code, o.name AS organisation, m.meeting_date, d.title, d.url, m.page_no, m.term, m.count, m.snippet, m.money,
                      {SCORE_SQL} AS s FROM mentions m JOIN documents d ON d.id = m.document_id
               JOIN organisations o ON o.ods_code = m.ods_code
               WHERE m.ods_code = :c AND m.theme = :t ORDER BY s DESC, m.meeting_date DESC""", c=code, t=theme)
    if meeting != "All meetings":
        ex = ex[ex.meeting_date.astype(str) == meeting]
    excerpt_cards(ex, f"orgex_{code}", show_org=False)


def org_documents(docs: pd.DataFrame) -> None:
    docs = docs.assign(Folder=docs.path.map(lambda p: str(settings.CORPUS_DIR / p)), when=pd.to_datetime(docs.meeting_date),
                       original=docs.original_removed.map(lambda d: "Kept" if pd.isna(d) else "Removed, text kept"),
                       kind=[k if t == BOARD else DOCTYPES.label(t) for k, t in zip(docs.kind, docs.doc_type)])
    st.dataframe(
        docs[["when", "kind", "title", "page_count", "ocr_pages", "url", "original", "Folder"]].rename(columns={
            "when": "Date", "kind": "Type", "title": "Document", "page_count": "Pages", "ocr_pages": "Pages without text", "url": "Paper", "original": "Original file"}),
        hide_index=True, width="stretch", column_config={"Paper": st.column_config.LinkColumn(display_text="Open", width="small"),
                                                         "Date": st.column_config.DateColumn(format="D MMM YYYY"), "Document": st.column_config.TextColumn(width="large")})


def period_words() -> str:
    m = st.session_state.get("f_months", 12)
    return PERIODS[m].lower() if m else "all time"


def themes():
    head("Themes", "What boards are writing about, how much, and whether it is growing.")
    if empty_state():
        return
    arrive("theme_view")
    view = st.segmented_control("View", ["At a glance", "One theme", "Compare organisations"], default="At a glance", key="theme_view", label_visibility="collapsed") or "At a glance"
    r = reading().only(f_type(), f_since())
    if r.read.empty:
        st.info("No dated papers in this period. Choose a longer period in the filters.")
    elif view == "At a glance":
        glance(r)
    elif view == "One theme":
        one_theme(r)
    else:
        with card("heat"):
            heat_map(r)


def glance(r: tracking.Reading) -> None:
    """Every theme as a card: how much, which way it is going, and its shape over time."""
    keys = list(LABEL)
    now = tracking.share(r, [], keys).set_index("theme").share.sort_values(ascending=False)
    qs, mv = tracking.quarters(reading().only(f_type()), keys).sort_values("quarter"), shifts()
    o = tracking.overall(mv).set_index("theme") if len(mv) else pd.DataFrame()
    orgs_with, n = r.hits.groupby("theme").ods_code.nunique(), r.read.ods_code.nunique()
    cards = []
    for theme, share in now.items():
        way, note = "same", "steady"
        if theme in o.index:
            way = tracking.way(o.recent[theme], o.previous[theme])
            note = "steady" if way == "same" else f"{'▲' if way == 'up' else '▼'} {o.change[theme]:+.1f} points in 3 months"
        cards.append(f'<div class="card s4 half" {tap(f"theme:{theme}")}><h2>{escape(LABEL[theme])}</h2><div style="display:flex;align-items:baseline;gap:0.8rem;margin-top:0.3rem">'
                     f'<span class="num low" style="margin:0">{tracking.pct(share)}</span><b class="{way}">{note}</b></div><div class="sub">of pages, at {orgs_with.get(theme, 0)} of {n} organisations</div>'
                     f'<div class="bleed">{drawing.spark(qs[qs.theme == theme].share.tolist(), K[WAY_COLOUR[way]], height=84)}</div></div>')
    follow(surface(legend(("up", "Rising"), ("same", "Steady"), ("down", "Falling")) + f'<div class="grid" style="margin-top:0.6rem">{"".join(cards)}</div>', "glance"))
    st.caption(f"Share of pages, {period_words()}. The small charts show each quarter with papers from at least {tracking.MIN_ORGS} organisations.")


def block(fill: str, title: str, num: str, under: str, go: str = "", size: str = "low", span: str = "s4") -> str:
    """A coloured card with one figure."""
    return (f'<div class="card {span} half fill-{fill}" {tap(go) if go else ""}><h2>{escape(title)}</h2><div class="num {size}">{escape(num)}</div>'
            f'<div class="sub" style="margin:0">{escape(under)}</div></div>')


def one_theme(r: tracking.Reading) -> None:
    keys = list(LABEL)
    want = st.session_state.get("org_theme")
    start = want if want in LABEL else TAX.about.get("start_theme")
    key = st.columns([2, 1])[0].selectbox("Theme", keys, index=keys.index(start) if start in keys else 0, format_func=LABEL.get, label_visibility="collapsed", key=f"theme_pick_{nav()}")
    st.html(f'<p class="note">{escape(TAX.themes[key].why)}</p>')
    if not (r.hits.theme == key).any():
        st.info("No mentions of this theme in the period.")
        return
    by_org = tracking.share(r, ["ods_code", "organisation"], [key]).merge(r.read.groupby("ods_code", as_index=False).pages.sum())
    some = by_org[by_org.share > 0]
    mv = shifts()
    mv = mv[mv.theme == key]
    if len(mv):
        o = tracking.overall(mv).iloc[0]
        way = tracking.way(o.recent, o.previous)
        change = block({"up": "teal", "down": "orange"}.get(way, "yellow"), "Change in 3 months", "Steady" if way == "same" else f"{o.change:+.1f} points",
                       f"{tracking.pct(o.previous)} to {tracking.pct(o.recent)}, at {len(mv)} organisations")
    else:
        change = block("yellow", "Change in 3 months", "Not known", "Too little history to compare")
    lead = some[some.pages >= tracking.MIN_PAGES].sort_values("share", ascending=False).head(14).assign(short=lambda d: tracking.names(d.organisation))
    boards = f_type() in (None, "icb")
    vals = r.only("icb").read.groupby("ods_code").pages.sum()
    vals = by_org.set_index("ods_code").share.reindex(vals.index[vals >= 30])
    who = share_rows(lead, "short", lambda x: f"org:{x.ods_code}:{key}") if len(lead) else '<div class="sub">No organisation has enough pages in this period.</div>'
    parts = [block("blue", "Share of pages", tracking.pct(tracking.share(r, [], [key]).share.iloc[0]), period_words().capitalize()), change,
             block("peach", "Organisations", f"{len(some)} of {len(by_org)}", "mention it at least once"),
             f'<div class="card {"s7" if boards else "s12"}"><h2>Who writes about it most</h2><div class="sub">Share of pages. Choose one to read the passages.</div><div style="--bar:38%">{who}</div></div>']
    if boards:
        drawn = england(vals, lambda v: f"{tracking.pct(v)} of pages", tracking.pct, lambda c: f"org:{c}:{key}")
        parts.append(f'<div class="card s5"><h2>Where</h2><div class="sub">Integrated care boards. Darker is more of their pages.</div><div style="max-width:470px;margin:auto">{drawn}</div></div>')
    follow(surface(f'<div class="grid">{"".join(parts)}</div>', f"theme_{key}"))
    qs = tracking.quarters(r, [key])
    if len(qs) > 1:
        with card("trend"):
            st.markdown("**Over time**")
            chart(charts.trend(qs.assign(who="All organisations")), f"trend_{key}")
            if qs.orgs.min() < 30:
                st.caption("Share of pages in each quarter. The early ones rest on few organisations, so treat them as a rough guide.")

    st.subheader("In their own words")
    kind = f_type()
    terms = q("""SELECT m.term AS Term, SUM(m.count) AS Mentions, COUNT(DISTINCT m.ods_code) AS Organisations
                 FROM mentions m JOIN organisations o ON o.ods_code = m.ods_code
                 WHERE m.theme = :t AND m.meeting_date >= :s AND (:k IS NULL OR o.org_type = :k) GROUP BY m.term ORDER BY 2 DESC""",
              t=key, s=since_iso(), k=kind)
    count = dict(zip(terms.Term, terms.Mentions))
    term = st.pills("Term", terms.Term.head(14).tolist(), format_func=lambda t: f"{t}  {count[t]:,}", key=f"term_{key}", label_visibility="collapsed")
    ex = q(f"""SELECT m.ods_code, o.name AS organisation, o.org_type, m.theme, m.meeting_date, d.title, d.url, m.page_no, m.term, m.count,
                      m.snippet, m.money, {SCORE_SQL} AS s FROM mentions m JOIN documents d ON d.id = m.document_id
               JOIN organisations o ON o.ods_code = m.ods_code
               WHERE m.theme = :t AND m.meeting_date >= :s AND (:k IS NULL OR o.org_type = :k) AND (:w IS NULL OR m.term = :w)
               ORDER BY s DESC, m.meeting_date DESC LIMIT 200""", t=key, s=since_iso(), k=kind, w=term)
    ex = ex.assign(n=ex.groupby("ods_code").cumcount()).query("n < 2").reset_index(drop=True)  # not one organisation's pack filling the page
    excerpt_cards(ex, f"themeex_{key}", limit=20)
    with st.expander("All words found"):
        st.dataframe(terms, hide_index=True, width="stretch", height=300,
                     column_config={"Mentions": st.column_config.ProgressColumn(min_value=0, max_value=int(terms.Mentions.max() or 1), format="%d")})


def heat_map(r: tracking.Reading) -> None:
    kinds = sorted(r.read.org_type.unique())
    a, b = st.columns([3, 2], vertical_alignment="center")
    kind = a.segmented_control("Organisations", kinds, default=kinds[0], format_func=lambda k: settings.org_type_label(k) + "s", key="heat_kind",
                               label_visibility="collapsed") or kinds[0]
    r = r.only(kind)
    pages = r.read.groupby("ods_code").pages.sum()
    s = tracking.share(r, ["ods_code", "organisation"], list(LABEL))
    s = s[s.ods_code.isin(pages.index[pages >= tracking.MIN_PAGES])]
    prio = ranking().set_index("ods_code").score
    names = s.drop_duplicates("ods_code").assign(p=lambda d: d.ods_code.map(prio).fillna(-1)).sort_values("p", ascending=False)
    everyone = b.toggle(f"Show all {len(names)}", value=False, help="Otherwise the 20 with the highest priority") if len(names) > 20 else True
    keep = names if everyone else names.head(20)
    st.caption(f"Share of each organisation's pages that mention a theme, {period_words()}. Highest priority first. Click a cell to read the passages.")
    s = s[s.ods_code.isin(keep.ods_code)].assign(label=lambda d: d.theme.map(LABEL))
    hit = chart(charts.heat(s, keep.organisation.tolist(), s.groupby("label").share.mean().sort_values(ascending=False).index.tolist()), f"heat_{kind}", "cell")
    if hit and hit.get("ods_code"):
        open_org(hit["ods_code"], hit.get("theme"))
    with st.expander("View as a table"):
        st.dataframe(s.pivot_table(index="organisation", columns="label", values="share").round(1), width="stretch")


# --------------------------------------------------------------------------------------- map --
GEO = settings.CONFIG_DIR / "geo" / "icb-2026.geojson"


def england(vals: pd.Series, shown, label, go, change: bool = False, chosen: str | None = None, london: bool = False) -> str:
    """The map of integrated care boards as HTML: `vals` by code, and how to put a value in words, on the map, and where a click on a code goes."""
    icbs = orgs()
    icbs = icbs[icbs.org_type == "icb"]
    areas = {}
    for code, name in zip(icbs.ods_code, icbs.name):
        v = vals.get(code)
        v = None if v is None or pd.isna(v) else float(v)
        areas[drawing.key(name)] = {"name": name, "value": v, "shown": "no recent papers" if v is None else shown(v), "label": "" if v is None else label(v), "go": go(code)}
    known = [a["value"] for a in areas.values() if a["value"] is not None]
    high = max((abs(v) for v in known), default=1) or 1
    return drawing.england(GEO, areas, drawing.SWING if change else drawing.RAMP, -high if change else min(known, default=0), high, chosen, london)


def ramp(change: bool, *words: str) -> str:
    stops = ",".join(drawing.SWING if change else drawing.RAMP)
    return f'<div class="ramp"><span>{words[0]}</span><i style="background:linear-gradient(90deg,{stops})"></i><span>{words[1]}</span></div>'


def map_values(pick: str, change: bool) -> pd.DataFrame:
    """Every organisation with a figure for what the map shows, highest first."""
    ranked = standings()
    if pick == "priority":
        vals = ranked.set_index("ods_code").score
    elif change:
        m = shifts()
        vals = m[m.theme == pick].set_index("ods_code").change
    else:
        r = reading().only(None, f_since())
        pages = r.read.groupby("ods_code").pages.sum()
        s = each_share()
        vals = s[s.theme == pick].set_index("ods_code").share
        vals = vals[pages.reindex(vals.index) >= 30]
    out = ranked.assign(value=ranked.ods_code.map(vals)).dropna(subset=["value"])
    return out if pick == "priority" else out.sort_values("value", ascending=False).reset_index(drop=True)


def map_page():
    if empty_state():
        return
    head("Map", "Choose an area or a name to see why it stands out.")
    if not drawing.shapes(GEO):
        st.info("The boundary file config/geo/icb-2026.geojson is missing.")
        return
    _map_room()


@st.fragment
def _map_room() -> None:
    state, options = st.session_state, {"priority": "Priority score"} | LABEL
    left, middle, right = split("map", [27, 45, 30])
    with middle:
        a, b = st.columns([3, 2], vertical_alignment="center")
        pick = a.selectbox("Colour the map by", list(options), format_func=options.get, label_visibility="collapsed", key="map_page_pick")
        how = "Now"
        if pick != "priority":
            how = b.segmented_control("Show", ["Now", "3-month change"], default="Now", label_visibility="collapsed", key="map_how") or "Now"
    change = how != "Now"
    df = map_values(pick, change)
    words = (lambda v: f"priority score {v:.0f}") if pick == "priority" else (lambda v: f"{v:+.1f} points in 3 months") if change else (lambda v: f"{tracking.pct(v)} of pages")
    short = points if change else (lambda v: f"{v:.0f}") if pick == "priority" else tracking.pct
    everyone = standings()
    code = state.get("sel") if state.get("sel") in set(everyone.ods_code) else (df.ods_code.iloc[0] if len(df) else None)
    o = orgs().set_index("ods_code")
    place = drawing.key(o["name"][code] if o.org_type[code] == "icb" else home_area(code)) if code else None
    vals = df.set_index("ods_code").value
    icb_vals = map_values_all(pick, change) if f_type() else vals
    known = icb_vals[icb_vals.index.isin(o.index[o.org_type == "icb"])].dropna()  # the list takes its colours from the map's scale
    high = float((known.abs() if change else known).max()) if len(known) else 1.0
    low = -high if change else float(known.min()) if len(known) else 0.0

    def badge(v: float) -> str:
        fill = drawing.shade((v - low) / ((high - low) or 1), drawing.SWING if change else drawing.RAMP)
        return f'<span class="badge" style="background:{fill};color:{drawing.ink_on(fill)}">{short(v)}</span>'

    def under(r) -> str:
        first = next((SIGNAL_NAMES[k] for k, _ in reasons(r.why) if k in SIGNAL_NAMES), "Nothing raised")
        return first if pick == "priority" else settings.org_type_label(r.org_type)

    with left:
        rows = "".join(f'<div class="pickrow{" on" if r.ods_code == code else ""}" {tap(f"sel:{r.ods_code}")}><i>{i}</i><div><b>{escape(tracking.short(r.organisation))}</b><small>{escape(under(r))}</small></div>'
                       f"{badge(r.value)}</div>" for i, r in enumerate(df.itertuples(), 1))
        title = "Start here" if pick == "priority" else "Biggest rises first" if change else "Highest first"
        hit = surface(f'<div class="card panel" data-keep="{pick}{how}{f_type()}"><h2>{title}</h2><div class="sub">{len(df)} organisations. Trusts are in this list; the map shows boards.</div>{rows}</div>', "maplist")
    with middle:
        draw = lambda **kw: england(icb_vals, words, short, lambda c: f"sel:{c}", change, place, **kw)
        close_up = draw(london=True)
        sea = (f'<div class="card sea">{draw().replace("<svg class=\"england\"", "<svg class=\"england whole\"", 1)}{f'<div class="london">London{close_up}</div>' if close_up else ""}'
               f'{ramp(change, "Less", "More") if change else ramp(change, "Lower", "Higher")}</div>')
        hit = surface(sea, "mapsea") or hit
    if hit and hit.startswith("sel:"):
        state.sel = hit[4:]
        st.rerun(scope="fragment")
    with right:
        if code:
            r = next(everyone[everyone.ods_code == code].itertuples())
            said = f"{words(vals[code]).capitalize()} on {lower_first(LABEL[pick])}." if code in vals and pick != "priority" else f"Too few pages to {'compare' if change else 'say'}."
            note = "" if pick == "priority" else f'<div class="notice" style="margin:0.6rem 0 0">{escape(said)}</div>'
            html = brief(r, None if pick == "priority" else pick).replace('<div class="trio">', note + '<div class="trio">', 1)
            follow(surface(f'<div class="card panel" data-keep="{code}">{html}</div>', "mapbrief"))
        else:
            st.info("Nobody has enough pages in this period to show.")
    st.caption("Grey means too few recent pages. Choosing a trust outlines the board area it sits in. Boundaries: Office for National Statistics, April 2026.")
    with st.expander("View as a table"):
        if len(df):
            clickable(pd.DataFrame({"Organisation": df.organisation, options[pick] if not change else "Change, points": df.value.round(1)}), df.ods_code, f"maptable_{pick}_{how}", height=460,
                      themes=None if pick == "priority" else pd.Series([pick] * len(df)))


def map_values_all(pick: str, change: bool) -> pd.Series:
    """What the map shows for the boards, when the list beside it is narrowed to another kind of organisation."""
    if pick == "priority":
        return standings_all().set_index("ods_code").score
    m = _shifts(doc_choice()) if change else each_share()
    return m[m.theme == pick].set_index("ods_code")["change" if change else "share"]


def search():
    head("Search", "Every page of every paper. Click a result to open the original at that page.")
    if empty_state():
        return
    examples = TAX.about.get("searches") or []
    term = st.text_input("Search", placeholder='e.g. "waiting list" recovery', label_visibility="collapsed", icon=":material/search:", key="search_box")
    if not term:
        st.caption("Use quotes for an exact phrase, OR between alternatives, and * for word endings (recruit*).")
        if examples:
            st.markdown("**Try**")

            def fill():
                st.session_state.search_box = st.session_state.search_example or ""

            st.pills("Examples", examples, key="search_example", on_change=fill, label_visibility="collapsed")
        return
    df, total = find.search(ENGINE, term, since_iso(), f_type())
    if df.empty:
        st.info("No pages match. Try fewer words, OR between alternatives, or a longer period in the filters.")
        return
    who = find.by_organisation(ENGINE, term, since_iso(), f_type())
    st.markdown(f"**{total:,} pages** across **{len(who)} organisations**" + (f", best {len(df)} listed" if total > len(df) else ""))
    left, right = split("search", [3, 2])
    qs = find.by_quarter(ENGINE, term, f_type())
    qs = qs[qs.orgs >= tracking.MIN_ORGS].tail(6)
    if len(qs) > 1:
        with right, card("searchtrend"):
            st.markdown("**Is it coming up more?**")
            way = tracking.way(qs.share.iloc[-1], qs.share.iloc[-2])
            word = {"up": "▲ up on the quarter before", "down": "▼ down on the quarter before"}.get(way, "about the same as the quarter before")
            st.html(f'<div style="display:flex;align-items:baseline;gap:0.8rem"><span class="num low" style="margin:0">{tracking.pct(qs.share.iloc[-1])}</span><b class="{way}">{word}</b></div>')
            surface(drawing.spark(qs.share.tolist(), K[WAY_COLOUR[way]], height=84), "searchtrend")
            st.caption(f"Share of pages each quarter, from {qs.quarter.iloc[0]:%b %Y}.")
    with right, card("searchwho"):
        st.markdown("**Who mentions it most**")
        lead = who[who.read >= tracking.MIN_PAGES].sort_values("share", ascending=False).head(12)
        if len(lead):
            follow(surface(share_rows(lead.assign(short=tracking.names(lead.organisation)), "short", lambda r: f"org:{r.ods_code}"), "searchwho"))
            st.caption("Share of each organisation's pages in this period.")
    with left:
        spread = df.assign(n=df.groupby("ods_code").cumcount()).sort_values("n", kind="stable")  # one from each organisation before seconds
        excerpt_cards(spread.reset_index(drop=True), "search", limit=40)


def signals():
    head("Signals", "Passages and figures the rules picked out. They are prompts to read, not conclusions.")
    if empty_state():
        return
    df = by_type(signals_frame())
    if f_since():
        when = pd.to_datetime(df.meeting_date)
        df = df[when.isna() | (when >= pd.Timestamp(f_since()))]
    arrive("sig_days")
    raised = {0: "All in this period", 7: "Raised in the last 7 days", 14: "Last 14 days", 30: "Last 30 days"}
    days = st.segmented_control("When raised", list(raised), default=0, format_func=raised.get, key="sig_days", label_visibility="collapsed") or 0
    if days:
        df = df[pd.to_datetime(df.created) >= pd.Timestamp.now() - pd.Timedelta(days=days)]
    if df.empty:
        st.info("No signals in this period.")
        return
    rows = collapse(df)
    n = rows.signal_type.value_counts()
    colour = rows.signal_type.map(lambda k: SIGNAL_COLOUR.get(k, "orange"))
    order = sorted(n.index, key=lambda k: (list(FAMILY).index(SIGNAL_COLOUR.get(k, "orange")), -n[k]))
    only = st.session_state.get("sig_only", "")
    chosen = [k for k in n.index if only in (k, SIGNAL_COLOUR.get(k, "orange"))]
    if not chosen:
        only, chosen = "", list(n.index)
    fills = {"violet": "violet", "green": "teal", "blue": "blue", "orange": "orange"}
    have = [c for c in FAMILY if (colour == c).any()]
    blocks = "".join(block(fills[c], FAMILY[c], f"{int((colour == c).sum()):,}", f"at {rows.ods_code[colour == c].nunique()} organisations", f"only:{'' if only == c else c}", "mid", f"s{12 // len(have)}") for c in have)
    bars = "".join(bar_row(SIGNAL_NAMES.get(k, k), 100 * n[k] / n.max(), f"{n[k]:,}", SIGNAL_COLOUR.get(k, "orange"), f"only:{'' if only == k else k}") for k in order)
    hit = surface(f'<div class="grid">{blocks}<div class="card s12"><h2>How many of each kind</h2><div class="sub">Choose a kind or a coloured card to list only that, and again to list them all.</div>'
                  f'<div class="rows" style="--bar:62%">{bars}</div></div></div>', "sigkinds")
    if hit is not None:
        st.session_state.sig_only = hit.removeprefix("only:")
        st.rerun()
    with card("siglist"):
        st.markdown(f"**{FAMILY.get(only) or SIGNAL_NAMES.get(only, only)}**" if only else "**All signals, strongest first**")
        signal_picker(df[df.signal_type.isin(chosen)], "allsig", 700, detail=True, buttons=False)


def coverage():
    head("Coverage and health", "What has been collected from each organisation, and what needs a person.")
    df = q("""SELECT o.ods_code, o.name, o.org_type,
                     (SELECT GROUP_CONCAT(DISTINCT s.status) FROM sources s WHERE s.ods_code = o.ods_code AND s.enabled) AS listing,
                     (SELECT MAX(s.last_ok) FROM sources s WHERE s.ods_code = o.ods_code) AS last_ok,
                     (SELECT MAX(s.last_error) FROM sources s WHERE s.ods_code = o.ods_code AND s.enabled AND s.status != 'ok') AS problem,
                     SUM(d.status = 'analysed') AS analysed,
                     SUM(d.status IN ('discovered','fetched','extracted')) AS waiting,
                     SUM(d.status = 'blocked') AS blocked, SUM(d.status = 'failed') AS failed,
                     SUM(COALESCE(d.ocr_pages, 0)) AS no_text_pages,
                     MAX(CASE WHEN d.status = 'analysed' AND COALESCE(d.doc_type, 'board') = 'board' THEN d.meeting_date END) AS latest
              FROM organisations o LEFT JOIN documents d ON d.ods_code = o.ods_code
              WHERE o.status = 'active' GROUP BY o.ods_code ORDER BY o.org_type DESC, o.name""")
    df["listing"] = df.listing.fillna("no listing URL")
    counts_cols = ["analysed", "waiting", "blocked", "failed", "no_text_pages"]
    df[counts_cols] = df[counts_cols].fillna(0).astype(int)

    def state(r):
        if r.blocked or "blocked" in r.listing:
            return "Blocked: use inbox"
        if r.listing == "no listing URL":
            return "No listing URL"
        if "new" in r.listing and not r.analysed:
            return "Not run yet"
        if not r.analysed:
            return "Nothing collected"
        if r.listing != "ok":
            return "Listing problem"
        return "OK"

    df["State"] = df.apply(state, axis=1)
    df = by_type(df)
    counts = df.State.value_counts()
    cols = tiles("coverage", max(len(counts), 1))
    for col, (name, n) in zip(cols, counts.items()):
        col.metric(name, int(n), border=True)
    only = st.toggle("Only show organisations needing attention")
    view = df[df.State != "OK"] if only else df
    view = view.assign(latest=pd.to_datetime(view.latest), last_ok=pd.to_datetime(view.last_ok))
    st.dataframe(
        view[["State", "ods_code", "name", "analysed", "waiting", "failed", "blocked", "no_text_pages", "latest", "last_ok", "problem"]].rename(columns={
            "ods_code": "ODS", "name": "Organisation", "analysed": "Analysed", "waiting": "Waiting", "failed": "Failed",
            "blocked": "Blocked", "no_text_pages": "Pages without text", "latest": "Latest meeting",
            "last_ok": "Listing last read", "problem": "Problem"}),
        hide_index=True, width="stretch", height=600, column_config={"State": st.column_config.TextColumn(width=135),
                                                                     **{c: st.column_config.DateColumn(format="D MMM YYYY", width=115) for c in ("Latest meeting", "Listing last read")}},
    )
    st.caption(f"For blocked sites, save the PDFs into `{settings.INBOX_DIR}/<ODS code>/` and run `uv run papers ingest`.")
    nat = q("""SELECT dataset AS Dataset, release AS Release, fetched_at AS Fetched, rows_loaded AS "Figures loaded", release_url AS Source
               FROM national_files ORDER BY dataset""")
    st.subheader("National datasets")
    if nat.empty:
        st.caption("None downloaded yet. Run `uv run papers national`.")
    else:
        st.dataframe(nat, hide_index=True, width="stretch", column_config={"Source": st.column_config.LinkColumn(display_text="Open")})
    pace = q("""SELECT host AS Site, ROUND(delay, 1) AS "Seconds between requests", ROUND(floor, 1) AS "Fastest allowed",
                       crawl_delay AS "Site's stated crawl delay", last_run_requests AS "Requests last run",
                       last_run_rejections AS "Pushed back last run", throttled AS "Throttled (all time)",
                       dropped AS "Dropped (all time)", blocked AS "Refused (all time)"
                FROM host_stats ORDER BY last_run_rejections DESC, delay DESC""")
    st.subheader("Pacing")
    if pace.empty:
        st.caption("No run has recorded pacing yet.")
    else:
        req, rej = int(pace["Requests last run"].sum()), int(pace["Pushed back last run"].sum())
        c = st.columns(4)
        c[0].metric("Requests last run", f"{req:,}")
        c[1].metric("Pushed back", f"{rej / max(req, 1):.1%}")
        c[2].metric("Sites at fastest allowed pace", int((pace["Seconds between requests"] <= pace["Fastest allowed"]).sum()))
        c[3].metric("Sites slowed down", int((pace["Seconds between requests"] > pace["Fastest allowed"]).sum()))
        st.caption("Each site speeds up while it keeps answering and slows down when it pushes back; the pace it settles at is kept for the next run.")
        st.dataframe(pace, hide_index=True, width="stretch", height=260)
    runs = q("SELECT started, finished, command, summary FROM runs ORDER BY id DESC LIMIT 10")
    st.subheader("Recent runs")
    st.dataframe(runs, hide_index=True, width="stretch")
    errs = q("""SELECT e.at, e.ods_code, e.stage, e.level, e.message FROM run_events e
                WHERE e.level != 'info' ORDER BY e.id DESC LIMIT 200""")
    with st.expander(f"Warnings and errors from recent runs ({len(errs)})"):
        st.dataframe(errs, hide_index=True, width="stretch")


def export():
    head("Export", "One row per organisation, for a spreadsheet or your CRM.")
    if empty_state():
        return
    st.caption("One row per organisation with its top themes, rising themes, signals and key excerpts over the last 12 months. "
               "Column names import into HubSpot as company properties; match on ODS code or company name.")
    df = pd.DataFrame(crm_rows(ENGINE, TAX))
    st.download_button("Download CSV", df.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"crm-organisations-{date.today().isoformat()}.csv", mime="text/csv")
    st.dataframe(df, hide_index=True, width="stretch", height=600)


@st.cache_data(ttl=300)
def peer_figures(org_type: str) -> pd.DataFrame:
    """The latest value of every published measure for every active organisation of one type."""
    return q("""SELECT m.dataset, m.measure, m.ods_code, m.value FROM metrics m JOIN organisations o ON o.ods_code = m.ods_code
                WHERE o.org_type = :t AND o.status = 'active' AND m.period = (
                    SELECT MAX(x.period) FROM metrics x WHERE x.dataset = m.dataset AND x.measure = m.measure AND x.ods_code = m.ods_code)""",
             t=org_type)


def _num(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 100 or float(v).is_integer() else f"{v:,.2f}"


def published_figures(ods_code: str, org_type: str) -> None:
    """Figures NHS England publishes for this organisation, set against others of its type."""
    m = q("""SELECT dataset, measure, label, period, value FROM metrics WHERE ods_code = :c ORDER BY period""", c=ods_code)
    if m.empty:
        st.info("No published figures have been loaded for this organisation.")
        return
    kind = settings.org_type_label(org_type).lower() + "s"
    m["period"], m["label"] = pd.to_datetime(m.period), m.label.str.replace(r"\bRP\b", "reporting period", regex=True)
    latest = m.sort_values("period").groupby(["dataset", "measure"]).tail(1)
    peers = peer_figures(org_type)
    rows = []
    for r in latest.itertuples():
        others = peers[(peers.dataset == r.dataset) & (peers.measure == r.measure)].value
        if len(others) >= 5:
            mid, pos = float(others.median()), 100 * float((others <= r.value).mean())
            gap = "About the same" if mid == 0 or abs(r.value - mid) <= 0.05 * abs(mid) else ("Above" if r.value > mid else "Below")
        else:
            mid, pos, gap = None, None, "Too few to compare"
        rows.append({"Measure": r.label, "Month": r.period.strftime("%b %Y"), "This organisation": _num(r.value),
                     "Middle value": _num(mid) if mid is not None else "", "Against the middle": [gap], "Position": pos,
                     "Compared with": len(others), "Dataset": r.dataset})
    stands_out = sorted((x for x in rows if x["Position"] is not None and (x["Position"] >= 80 or x["Position"] <= 20)
                         and x["Against the middle"][0] in ("Above", "Below")), key=lambda x: -abs(x["Position"] - 50))[:4]
    if stands_out:
        st.subheader("Where it stands out")
        for col, x in zip(tiles("figures", 4), stands_out):
            with col, card(f"stand_{re.sub(r'[^A-Za-z0-9]+', '_', x['Measure'])[:40]}", height="stretch"):
                st.html(f'<div class="num low">{escape(x["This organisation"])}</div><div class="sub">typical {escape(x["Middle value"])}</div>')
                st.markdown(_plain(x["Measure"]))
                st.caption(f"{x['Against the middle'][0]} {x['Position'] if x['Position'] >= 80 else 100 - x['Position']:.0f}% of {kind}, {x['Month']}")
    with card("measures"):
        st.markdown("**Every measure**")
        st.caption(f"National figures against the middle value for {kind}. Position runs from the lowest of the {kind} (0) to the highest (100); whether high "
                   "is good depends on the measure. Counts are not adjusted for population, so larger organisations sit higher.")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=min(520, 38 * (len(rows) + 1) + 4), column_config={
            "Measure": st.column_config.TextColumn(width="large"),
            "Position": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d"),
            "Against the middle": st.column_config.MultiselectColumn(options=["Above", "Below", "About the same", "Too few to compare"],
                                                                    color=["orange", "blue", "gray", "gray"])})
    m["label"] = m.measure.map(dict(zip(latest.measure, latest.label)))  # publishers reword a measure now and then
    long = m.groupby("measure").filter(lambda g: g.period.nunique() > 3)
    if long.empty:
        return
    with card("figures"):
        st.markdown("**Over time**")
        st.caption(f"This organisation beside the middle value for {kind}. Each chart has its own scale. Small numbers are held back by the publisher and show as gaps.")
        typical = q("""SELECT m.measure, m.period, m.value FROM metrics m JOIN organisations o ON o.ods_code = m.ods_code
                       WHERE o.org_type = :t AND o.status = 'active'""", t=org_type)
        typical = typical[typical.measure.isin(long.measure)].groupby(["measure", "period"], as_index=False).value.median()
        typical["period"], typical["label"] = pd.to_datetime(typical.period), typical.measure.map(dict(zip(long.measure, long.label)))
        name = "Middle value"
        key_to(name, "This organisation")
        chart(charts.figures(pd.concat([long.assign(who="This organisation"), typical.assign(who=name)])[["label", "period", "value", "who"]], name), f"figures_{ods_code}")


# ------------------------------------------------------------------------------------ manage --
LISTING_COLUMNS = ["url", "type", "follow", "include", "exclude", "depth", "link_only", "render", "disabled"]
RUN_PID = settings.DATA_DIR / "dashboard-run.pid"


def _changed():
    """Config was edited: load it into the database and drop cached queries."""
    with session() as s:
        registry.sync_registry(s)
    st.cache_data.clear()


def _run_in_progress() -> int | None:
    try:
        pid = int(RUN_PID.read_text())
    except (OSError, ValueError):
        return None
    return pid if schedule.alive(pid) else None


def _start_run(args: list[str], command: str = "run") -> None:
    import subprocess
    import sys

    settings.ensure_dirs()
    log = settings.LOG_DIR / f"dashboard-run-{pd.Timestamp.now():%Y%m%d-%H%M%S}.log"
    with log.open("w") as out:
        proc = subprocess.Popen([sys.executable, "-m", "paperscraper.cli", command, *args], stdout=out, stderr=subprocess.STDOUT,
                                cwd=settings.ROOT, start_new_session=True)
    RUN_PID.write_text(str(proc.pid))


def failure_log():
    st.caption("Everything that needs a person: listing pages that stopped working and documents that would not download.")
    src = q("""SELECT o.ods_code AS ODS, o.name AS Organisation, s.status AS Problem, s.failures AS "Failed runs",
                      s.last_error AS Detail, s.last_ok AS "Last worked", s.url AS Listing
               FROM sources s JOIN organisations o ON o.ods_code = s.ods_code
               WHERE s.enabled AND o.status = 'active' AND s.status IN ('error', 'empty', 'blocked')
               ORDER BY s.failures DESC, o.name""")
    st.markdown(f"**Listing pages not working ({len(src)})**")
    if src.empty:
        st.success("Every listing page was read on its last run.")
    else:
        st.dataframe(src, hide_index=True, width="stretch", column_config={"Listing": st.column_config.LinkColumn(display_text="Open")})
        st.caption("Fix one under **Edit organisation**. A run also looks for a replacement by itself once a listing "
                   f"has failed {settings.HEAL_AFTER} runs in a row. Blocked sites need the manual inbox.")
    docs = q("""SELECT d.id, o.name AS Organisation, d.status AS Problem, d.error AS Detail, d.title AS Document, d.url AS Link
                FROM documents d JOIN organisations o ON o.ods_code = d.ods_code
                WHERE d.status IN ('failed', 'blocked') ORDER BY o.name, d.id DESC""")
    st.markdown(f"**Documents not collected ({len(docs)})**")
    if docs.empty:
        st.success("No failed downloads.")
        return
    st.dataframe(docs.drop(columns="id"), hide_index=True, width="stretch",
                 column_config={"Link": st.column_config.LinkColumn(display_text="Open")})
    a, b, _ = st.columns([1, 1, 3])
    if a.button("Retry all on next run"):
        with ENGINE.begin() as c:
            c.execute(text("UPDATE documents SET status = 'discovered', error = NULL WHERE status IN ('failed', 'blocked')"))
        st.cache_data.clear()
        st.rerun()
    if b.button("Clear the log", help="Stop trying these documents. They stay recorded as skipped."):
        with ENGINE.begin() as c:
            c.execute(text("UPDATE documents SET status = 'skipped', error = 'dismissed: ' || COALESCE(error, '') WHERE status IN ('failed', 'blocked')"))
        st.cache_data.clear()
        st.rerun()


def _listing_rows(listings: list[dict]) -> pd.DataFrame:
    rows = [{c: l.get(c) for c in LISTING_COLUMNS} for l in listings] or [dict.fromkeys(LISTING_COLUMNS)]
    df = pd.DataFrame(rows, columns=LISTING_COLUMNS)
    for c in ("link_only", "render", "disabled"):
        df[c] = df[c].fillna(False).astype(bool)
    for c in ("url", "type", "follow", "include", "exclude"):
        df[c] = df[c].astype("string")
    df["depth"] = pd.to_numeric(df["depth"], errors="coerce")
    return df


def _listings_from(df: pd.DataFrame, original: list[dict]) -> list[dict]:
    """Rows of the editor back into sources.yaml form, keeping options the editor does not show."""
    extras = {l["url"]: {k: v for k, v in l.items() if k not in LISTING_COLUMNS} for l in original}
    out = []
    for r in df.to_dict("records"):
        url = (r.get("url") or "").strip() if isinstance(r.get("url"), str) else ""
        if not url:
            continue
        listing = {"url": url} | extras.get(url, {})
        for k in LISTING_COLUMNS[1:]:
            v = r.get(k)
            if v is None or v is False or (isinstance(v, float) and pd.isna(v)) or v is pd.NA or v == "":
                continue
            listing[k] = int(v) if k == "depth" else v
        out.append(listing)
    return out


def edit_organisation():
    rows = registry.load_orgs_csv()
    sources = registry.load_sources_yaml()
    by_name = {f"{r['name']} ({r['ods_code']})" + ("" if r["status"] == "active" else " · closed"): r for r in sorted(rows, key=lambda r: r["name"])}
    row = by_name[st.selectbox("Organisation", list(by_name))]
    code = row["ods_code"]
    entry = sources.get(code, {})
    types = sorted({r["org_type"] for r in rows} | set(settings.ORG_TYPE_LABELS))

    a, b = st.columns(2)
    name = a.text_input("Name", row["name"], key=f"name{code}")
    website = b.text_input("Website (home page)", row["website"], key=f"web{code}")
    c, d, e = st.columns(3)
    org_type = c.selectbox("Type", types, index=types.index(row["org_type"]), format_func=settings.org_type_label, key=f"type{code}")
    status = d.selectbox("Status", ["active", "closed"], index=0 if row["status"] == "active" else 1, key=f"status{code}",
                         help="Closed organisations keep their documents but are no longer read.")
    successor = e.text_input("Succeeded by (ODS code)", row["successor_code"], key=f"succ{code}",
                             help="For a merger: the code of the organisation that took over.")

    st.markdown("**Listing pages**")
    st.caption("One row per page that links to documents. Leave *type* empty for board papers, or choose `publications` for a page of "
               "annual reports and strategies. *follow*, *include* and *exclude* are patterns matched against link text and address.")
    edited = st.data_editor(
        _listing_rows(entry.get("listings") or []), num_rows="dynamic", hide_index=True, width="stretch", key=f"listings{code}",
        column_config={
            "url": st.column_config.TextColumn("Page address", width="large", required=True),
            "type": st.column_config.SelectboxColumn("Type", options=[PUBLICATIONS] + [t for t in DOCTYPES.types if t != BOARD]),
            "follow": st.column_config.TextColumn("Follow"), "include": st.column_config.TextColumn("Include"),
            "exclude": st.column_config.TextColumn("Exclude"),
            "depth": st.column_config.NumberColumn("Depth", min_value=0, max_value=4, step=1),
            "link_only": st.column_config.CheckboxColumn("Links without file names"),
            "render": st.column_config.CheckboxColumn("Needs a browser"),
            "disabled": st.column_config.CheckboxColumn("Paused"),
        })
    notes = st.text_area("Notes", entry.get("notes", ""), key=f"notes{code}", height=70)
    verified = st.checkbox("Checked by a person", bool(entry.get("verified")), key=f"ver{code}",
                           help="Protects these listings from being replaced automatically.")
    listings = _listings_from(edited, entry.get("listings") or [])

    a, b, c, d = st.columns(4)
    if a.button("Save", type="primary", key=f"save{code}"):
        bad = [f"{l['url']}: {k}" for l in listings for k in ("follow", "include", "exclude") if l.get(k) and not _valid_pattern(l[k])]
        if not name.strip():
            st.error("The organisation needs a name.")
        elif bad:
            st.error("These patterns are not valid: " + "; ".join(bad))
        else:
            registry.save_org({**row, "name": name.strip(), "website": website.strip(), "org_type": org_type, "status": status,
                               "successor_code": successor.strip().upper()}, listings=listings, notes=notes.strip(), verified=verified)
            _changed()
            st.success("Saved. The next run will use it.")
    if b.button("Test listings", key=f"test{code}", help="Reads the pages now and shows what would be collected. Nothing is downloaded."):
        _test_listings(code, listings)
    if c.button("Find automatically", key=f"find{code}", help="Looks for the board papers page starting from the website."):
        from paperscraper.finder import find_listing
        from paperscraper.http import Fetcher

        with st.spinner("Reading the website; this takes a minute or two ..."):
            hits = find_listing(Fetcher(), website.strip()) if website.strip() else []
        if hits:
            st.dataframe(pd.DataFrame(hits, columns=["Page", "Documents found"]), hide_index=True, width="stretch")
            st.caption("Copy the best one into the table above, test it, then save.")
        else:
            st.warning("Nothing found. The site may block automated reading or keep its papers somewhere unusual.")
    if d.button("Collect now", key=f"run{code}", disabled=bool(_run_in_progress()), help="Runs the pipeline for this organisation in the background."):
        _start_run(["--org", code])
        st.success("Started. Progress is under the Run tab.")


def _valid_pattern(p: str) -> bool:
    import re

    try:
        re.compile(p)
        return True
    except re.error:
        return False


def _test_listings(code: str, listings: list[dict]) -> None:
    from paperscraper.discover import discover_source
    from paperscraper.http import Blocked, Fetcher, FetchError
    from paperscraper.models import Source

    fetcher = Fetcher()
    for l in [x for x in listings if not x.get("disabled")]:
        src = Source(ods_code=code, url=l["url"], options={k: v for k, v in l.items() if k != "url"})
        try:
            with st.spinner(f"Reading {l['url']} ..."):
                cands = discover_source(fetcher, src, max_pages=8)
        except (Blocked, FetchError) as e:
            st.error(f"{l['url']}: {e}")
            continue
        if not cands:
            st.warning(f"{l['url']}: no document links found.")
            continue
        df = pd.DataFrame([{"Date": c.meeting_date, "Type": DOCTYPES.label(c.doc_type), "Title": c.title, "Link": c.url} for c in cands])
        cut = settings.SINCE.isoformat()
        st.success(f"{l['url']}: {len(df)} documents found (first 8 pages read). Board papers dated before {cut} are listed but not downloaded.")
        st.dataframe(df.sort_values("Date", ascending=False, na_position="last"), hide_index=True, width="stretch", height=260,
                     column_config={"Link": st.column_config.LinkColumn(display_text="Open")})


def add_organisation():
    st.caption("Any NHS organisation can be added by its ODS code: its name and website are looked up in the NHS directory.")
    a, b = st.columns([1, 2])
    code = a.text_input("ODS code", placeholder="e.g. RV5").strip().upper()
    types = sorted({r["org_type"] for r in registry.load_orgs_csv()} | set(settings.ORG_TYPE_LABELS))
    org_type = b.selectbox("Type", types, format_func=settings.org_type_label)
    if st.button("Look up and add", type="primary", disabled=not code):
        if any(r["ods_code"] == code for r in registry.load_orgs_csv()):
            st.warning("That organisation is already in the list; edit it under Edit organisation.")
            return
        try:
            row = registry.lookup_org(code)
        except Exception:
            st.error("That code was not found in the NHS directory.")
            return
        registry.save_org(row | {"org_type": org_type, "icb_name": ""}, listings=[], notes="Added from the dashboard; add a listing page.")
        _changed()
        st.success(f"Added {row['name']}. Open it under Edit organisation and use **Find automatically** to locate its board papers.")
    st.divider()
    st.caption("Mergers and closures: this checks every organisation against the NHS directory, marks closed ones, "
               "adds successors and passes listings on to them.")
    if st.button("Check for mergers and closures"):
        with st.spinner("Checking the NHS directory ..."):
            changes = registry.refresh_registry()
        if changes:
            _changed()
            st.write("\n".join(f"- {c}" for c in changes))
        else:
            st.success("No changes: the list matches the NHS directory.")
    problems = registry.check_config()
    with st.expander(f"Config check ({len(problems)} thing(s) to look at)"):
        st.write("\n".join(f"- {p}" for p in problems) or "Nothing to fix.")


def run_tab():
    pid = _run_in_progress()
    a, b, _ = st.columns([2, 1, 2])
    if a.button("Collect everything now", type="primary", disabled=bool(pid)):
        _start_run([])
        st.rerun()
    if b.button("Refresh"):
        st.cache_data.clear()
    weekly_schedule()
    older_papers()
    st.markdown("**Progress**")
    logs = sorted(settings.LOG_DIR.glob("dashboard-run-*.log"))
    if pid:
        st.info("A run is in progress. Refresh to see new lines.")
    if logs:
        st.caption(f"Latest run started from the dashboard: {logs[-1].name}")
        st.code("\n".join(logs[-1].read_text(errors="replace").splitlines()[-40:]) or "(starting)", language=None)
    else:
        st.caption("No run has been started from the dashboard yet. Scheduled and terminal runs appear under Coverage and health.")


def weekly_schedule() -> None:
    st.markdown("**Every week, by itself**")
    if not schedule.supported():
        st.caption("Automatic collection can be switched on here on a Mac only. Elsewhere, have your system's scheduler run `papers weekly`.")
        return
    now = schedule.status()
    if now and now["here"]:
        st.success(f"On: every {now['day']} at {now['hour']:02d}:00, or when the Mac next wakes. It checks for mergers, collects papers and national "
                   "figures, and writes the weekly summary.")
        if st.button("Switch off"):
            schedule.turn_off()
            st.rerun()
        return
    if now:
        st.warning("A weekly collection is on, but for another copy of this tool. Switching it on here replaces that one.")
    a, b, c = st.columns([1, 1, 2], vertical_alignment="bottom")
    day = a.selectbox("Day", schedule.DAYS, index=1)
    hour = b.selectbox("Time", range(24), index=7, format_func=lambda h: f"{h:02d}:00")
    if c.button("Switch on", help="Adds a job to your Mac account that runs even when this dashboard is closed."):
        try:
            schedule.turn_on(schedule.DAYS.index(day), hour)
        except Exception as e:
            st.error(f"Could not switch it on: {e}")
        else:
            st.rerun()


def older_papers() -> None:
    st.markdown("**Older papers**")
    a, b, _ = st.columns([1, 2, 1], vertical_alignment="bottom")
    months = a.selectbox("Go back", [6, 12, 18, 24], index=1, format_func=lambda m: f"{m} months")
    with session() as s:
        codes = [code for (code,) in s.execute(text("SELECT ods_code FROM organisations WHERE status = 'active'"))]
        n = pipeline.older_papers(s, settings.months_ago(date.today(), months), codes).count()
    size = n * float(q("SELECT COALESCE(AVG(bytes), 3500000) AS b FROM documents WHERE status = 'analysed'").b[0])
    if b.button("Collect older papers", disabled=not n or bool(_run_in_progress())):
        _start_run(["--months", str(months)], "backfill")
        st.rerun()
    st.caption(f"{n} board papers were seen on earlier runs but passed over for their age: about {size / 1e9:.1f} GB to download. They give trends "
               "and momentum something to compare with, and are not counted as new." if n else "Every older paper seen so far has been collected.")


@st.cache_data(ttl=300)
def _usage() -> dict[str, int]:
    with session() as s:
        return storage.usage(s)


def _size(n: float) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


KEEP_CHOICES = {None: "Keep every PDF", 24: "Delete after 2 years", 12: "Delete after 1 year", 6: "Delete after 6 months",
                0: "Text only: delete each PDF once it has been read and checked"}


def original_pdfs(busy: bool) -> None:
    st.markdown("**Original PDFs**")
    st.caption("Every paper is saved as formatted text: headings, lists, tables, words found in scans and pictures, and a link to each page on the NHS "
               "website. Search, excerpts and scores use that text, so the PDFs can go to save space. What is lost is the look of the page: charts, "
               "diagrams and photos. NHS sites do remove old papers, and then the link stops working and the text is all there is.")
    now = storage.keep_months()
    fixed = settings.KEEP_ORIGINALS_MONTHS is not None
    options = list(KEEP_CHOICES) if now in KEEP_CHOICES else [now, *KEEP_CHOICES]
    pick = st.radio("After each collection", options, index=options.index(now), disabled=fixed or busy,
                    format_func=lambda m: KEEP_CHOICES.get(m, f"Delete after {m} months"))
    if fixed:
        st.caption("Set by PAPERSCRAPER_KEEP_ORIGINALS_MONTHS in the .env file.")
    st.caption("Always kept: papers saved by hand, Word files, and any PDF whose text did not pass the check (too many blank pages, a picture that could "
               "not be read, or saved text that does not match the database). The time limits also keep papers behind a signal; text only does not.")

    with session() as s:
        waiting = len(pipeline.unconverted(s))
    if waiting:
        st.info(f"{waiting} papers were collected before formatted text was added. Their PDFs are kept until they are converted.")
        if st.button("Convert them now", disabled=busy, help="Reads the PDFs already on this computer. Nothing is downloaded. Progress is under the Run tab."):
            _start_run([], "convert")
            st.rerun()

    if pick is None:
        if now is not None and not fixed and st.button("Save choice"):
            storage.set_keep_months(None)
            st.rerun()
        return
    if st.button("See what would go"):
        with session() as s:
            found = storage.removable_originals(s, pick)
            st.session_state["orig_found"] = (pick, len(found), sum(x[2] for x in found))
    found = st.session_state.get("orig_found")
    if found and found[0] == pick:
        st.write(f"{found[1]} PDFs, {_size(found[2])}, can go now.")
        sure = st.checkbox("Yes, delete these PDFs now, and do the same after each collection. This cannot be undone.", disabled=busy)
        if st.button("Delete PDFs", disabled=not sure or busy):
            if not fixed:
                storage.set_keep_months(pick)
            with session() as s:
                storage.remove_originals(s, pick)
            st.session_state.pop("orig_found")
            st.cache_data.clear()
            st.rerun()


def storage_tab() -> None:
    use = _usage()
    st.dataframe(pd.DataFrame({"What": list(use), "Space used": map(_size, use.values())}), hide_index=True, width="content")
    busy = bool(_run_in_progress())
    if busy:
        st.info("A run is in progress. Clearing files is available once it has finished.")

    st.markdown("**Leftovers**")
    st.caption("Papers replaced by a better edition or left out because they are not a kind of document collected, and downloads that could not be read. "
               "Nothing in the dashboard uses them, but some have no other copy here.")
    left = use["Leftovers that can be cleared"]
    sure = st.checkbox(f"Yes, delete {_size(left)} of leftovers", disabled=not left or busy)
    if st.button("Clear leftovers", disabled=not sure or busy):
        with session() as s:
            storage.clear_leftovers(s)
        _usage.clear()
        st.rerun()

    original_pdfs(busy)

    st.markdown("**History backups**")
    kept = history.backups()
    newest = f"The newest is {kept[-1].name}, {_size(kept[-1].stat().st_size)}." if kept else "There is none yet."
    st.caption(f"Rankings, signal dates, passed-over documents, national figures and the config files, backed up after every full run to "
               f"`{history.backup_dir()}`. {newest} They sit on this computer: include that folder in your normal backup as well.")
    if st.button("Back up now"):
        path, warning = history.write_backup()
        (st.warning if warning else st.success)(warning or f"Written: {path.name}")


def _lines(text: str) -> list[str]:
    """One entry per non-empty line, without repeats."""
    return list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))


def edit_themes():
    from paperscraper import themes as T

    raw = T.load_raw()
    all_themes = raw["themes"]
    st.caption("A theme is a list of words and phrases the tool looks for on every page. Saving changes the theme file "
               f"({settings.shown(settings.TAXONOMY_YAML)}) and keeps a copy of the old one in data/backups/. Papers already collected only "
               "pick up a change once they have been read again.")
    for kind, msg in st.session_state.pop("th_msgs", []):
        getattr(st, kind)(msg)
    if T.pending_marker().exists():
        a, b = st.columns([3, 1], vertical_alignment="center")
        a.warning("The themes have changed since the papers were last read, so the charts still show the old themes.")
        if b.button("Read the papers again now", type="primary", disabled=bool(_run_in_progress()),
                    help="Takes a minute or two. Nothing is downloaded. Progress is under the Run tab."):
            T.pending_marker().unlink(missing_ok=True)
            _start_run([], "analyse")
            st.session_state["th_msgs"] = [("success", "Started. Progress is under the Run tab; press Refresh there when it finishes.")]
            st.rerun()

    new, n = "Add a new theme", st.session_state.get("th_n", 0)
    keys = [new, *all_themes]
    cur_key = st.session_state.get("th_cur")
    pick = st.selectbox("Theme", keys, index=keys.index(cur_key) if cur_key in keys else min(1, len(keys) - 1), key=f"th_pick_{n}",
                        format_func=lambda k: k if k == new else all_themes[k].get("label", k))
    st.session_state["th_cur"] = pick
    cur = {} if pick == new else all_themes[pick]
    k = f"{pick}_{n}"

    a, b = st.columns([3, 1])
    label = a.text_input("Name", cur.get("label", ""), key=f"th_label_{k}", placeholder="e.g. Peer support and recovery")
    weight = b.number_input("Weight", 0.0, 50.0, float(cur.get("weight", 1)), 0.5, key=f"th_weight_{k}",
                            help="How much each mention adds to an organisation's score. Most themes use 1 to 3; raise it for rarer, more telling language.")
    why = st.text_input("Why it matters", cur.get("why", ""), key=f"th_why_{k}", help="Shown on the Themes page, to remind readers what the theme is for.")
    c, d = st.columns(2)
    terms = _lines(c.text_area("Words and phrases, one per line", "\n".join(map(str, cur.get("terms") or [])), height=330, key=f"th_terms_{k}",
                               help="Capitals do not matter. Plurals ending in s are found too, and a space also matches a hyphen."))
    acronyms = _lines(d.text_area("Acronyms, one per line", "\n".join(map(str, cur.get("acronyms") or [])), height=130, key=f"th_acr_{k}",
                                  help="Capitals matter here, so WTE does not match 'wte'."))
    either = terms + acronyms
    was = {str(g).lower() for g in cur.get("needs_context") or []}
    guarded = d.multiselect("Only count these when the page has another match", either, default=[t for t in either if t.lower() in was],
                            key=f"th_guard_{k}", help="For words with other meanings, such as ERIC or IG.")
    money = d.checkbox("Also note £ figures quoted nearby", bool(cur.get("capture_money")), key=f"th_money_{k}")
    with st.expander("Advanced: extra weight for single terms, and patterns"):
        st.caption("A multiplier of 2 makes one term count double within this theme. Patterns are regular expressions, "
                   "for wording that a plain phrase cannot describe.")
        e, f = st.columns(2)
        boost = e.data_editor(pd.DataFrame([{"Term": t, "Multiplier": float(m)} for t, m in (cur.get("boost") or {}).items()],
                                           columns=["Term", "Multiplier"]).astype({"Term": "string", "Multiplier": "float"}),
                              num_rows="dynamic", hide_index=True, width="stretch", key=f"th_boost_{k}")
        patterns = f.data_editor(pd.DataFrame([{"Name": name, "Pattern": pat} for name, pat in (cur.get("patterns") or {}).items()],
                                              columns=["Name", "Pattern"]).astype("string"),
                                 num_rows="dynamic", hide_index=True, width="stretch", key=f"th_pat_{k}")

    data = dict(cur) | {
        "label": label.strip(), "weight": weight, "why": why.strip(), "capture_money": money, "terms": terms, "acronyms": acronyms,
        "needs_context": guarded,
        "boost": {str(r["Term"]).strip(): float(r["Multiplier"]) for r in boost.to_dict("records")
                  if isinstance(r["Term"], str) and r["Term"].strip() and pd.notna(r["Multiplier"])},
        "patterns": {str(r["Name"]).strip(): str(r["Pattern"]) for r in patterns.to_dict("records")
                     if isinstance(r["Name"], str) and r["Name"].strip() and isinstance(r["Pattern"], str) and r["Pattern"].strip()}}

    a, b, _ = st.columns([1, 2, 3])
    if a.button("Save theme", type="primary", key=f"th_save_{k}"):
        bad = [name for name, pat in data["patterns"].items() if not _valid_pattern(pat)]
        if not data["label"]:
            st.error("Give the theme a name.")
        elif not (terms or acronyms or data["patterns"]):
            st.error("Add at least one word, phrase or acronym.")
        elif bad:
            st.error("These patterns are not valid: " + ", ".join(bad))
        else:
            key = T.slug(data["label"], all_themes) if pick == new else pick
            try:
                T.save_theme(key, data)
            except Exception as err:
                st.error(f"Not saved: {err}")
            else:
                st.cache_data.clear()
                st.session_state.update(th_cur=key, th_n=n + 1, th_msgs=[("success", f"Saved '{data['label']}'.")])
                st.rerun()
    if b.button("Check how often these appear", key=f"th_check_{k}",
                help="Counts pages already collected that contain each word or phrase. Approximate: capitals are ignored here."):
        rows = []
        for t in either:
            try:
                found = int(q("SELECT COUNT(*) AS n FROM pages_fts WHERE pages_fts MATCH :t", t='"' + t.replace('"', " ") + '"').n[0])
            except Exception:
                found = None
            rows.append({"Word or phrase": t, "Pages found": found})
        if rows:
            df = pd.DataFrame(rows).sort_values("Pages found", ascending=False, na_position="last")
            st.dataframe(df, hide_index=True, width="stretch", height=min(420, 38 * (len(df) + 1) + 4),
                         column_config={"Pages found": st.column_config.ProgressColumn(min_value=0, max_value=max(int(df["Pages found"].max() or 1), 1), format="%d")})
            st.caption("A term found on thousands of pages is probably too general; one found on none may be worded differently in the papers.")

    if pick != new:
        with st.expander("Remove this theme"):
            used = T.references(raw, pick)
            if used:
                st.warning("This theme cannot be removed yet because it is used by " + ", ".join(used) + ". Those rules are in the "
                           f"`signals:` part of {settings.shown(settings.TAXONOMY_YAML)} and need changing first. To stop a theme counting without "
                           "removing it, set its weight to 0.")
            else:
                sure = st.checkbox(f"Yes, remove '{cur.get('label', pick)}'", key=f"th_sure_{k}")
                if st.button("Remove theme", disabled=not sure, key=f"th_del_{k}"):
                    T.remove_theme(pick)
                    st.cache_data.clear()
                    st.session_state.update(th_cur=None, th_n=n + 1, th_msgs=[("success", "Removed. A copy of the old file is in data/backups/.")])
                    st.rerun()


def manage():
    head("Manage")
    tabs = st.tabs(["Failure log", "Themes", "Edit organisation", "Add organisation and mergers", "Run", "Storage"])
    with tabs[0]:
        failure_log()
    with tabs[1]:
        edit_themes()
    with tabs[2]:
        edit_organisation()
    with tabs[3]:
        add_organisation()
    with tabs[4]:
        run_tab()
    with tabs[5]:
        storage_tab()


ORG_PAGE = st.Page(organisation, title="Organisations", url_path="organisation")
THEMES_PAGE = st.Page(themes, title="Themes", url_path="themes")
SIGNALS_PAGE = st.Page(signals, title="Signals", url_path="signals")
WORK_PAGE = st.Page(worklist, title="Worklist", url_path="worklist")
MAP_PAGE = st.Page(map_page, title="Map", url_path="map")
page = st.navigation({
    "": [st.Page(this_week, title="This week", url_path="this-week", default=True), WORK_PAGE, MAP_PAGE, ORG_PAGE, THEMES_PAGE, SIGNALS_PAGE, st.Page(search, title="Search", url_path="search")],
    "More": [
        st.Page(export, title="Export", url_path="export", icon=":material/download:"),
        st.Page(coverage, title="Coverage and health", url_path="coverage", icon=":material/monitor_heart:"),
        st.Page(manage, title="Manage", url_path="manage", icon=":material/settings:"),
    ],
}, position="top")
if page.url_path not in ("export", "coverage", "manage"):
    filters()
else:
    st.html("<span></span>")  # keeps the title where it is on the other pages
page.run()
