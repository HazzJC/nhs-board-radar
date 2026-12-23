"""The page-share measure, and every dashboard page drawing without an error, empty and with papers."""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from paperscraper import charts, drawing, settings, tracking
from paperscraper.analyse import load_taxonomy
from paperscraper.db import get_engine, session
from paperscraper.models import Document, Mention, Metric, Organisation, Page
from paperscraper.search import by_organisation, by_quarter
from paperscraper.signals import rebuild_signals

APP = Path(__file__).parents[1] / "dashboard" / "app.py"
TODAY = date.today()


def paper(s, code: str, ago: int, pages: int, hits: dict[str, int], doc_type: str = "board") -> Document:
    """A paper of so many pages, with each theme mentioned (twice over) on so many of them."""
    doc = Document(ods_code=code, url=f"https://t.example/{code}/{ago}/{doc_type}.pdf", title="Board pack", kind="pack", doc_type=doc_type, status="analysed",
                   meeting_date=TODAY - timedelta(days=ago), page_count=pages, path=f"{code}/{ago}")
    s.add(doc)
    s.flush()
    for theme, n in hits.items():
        for page in range(1, n + 1):
            for term in ("safe staffing", "vacancy rate"):
                s.add(Mention(document_id=doc.id, ods_code=code, meeting_date=doc.meeting_date, page_no=page, theme=theme, term=term, count=1, weight=2,
                              snippet=f"… the {term} was discussed <b>at length</b> with £2m …"))
    s.add(Page(document_id=doc.id, page_no=1, text="The vacancy rate was discussed at length."))
    return doc


def organisations(s, n: int = 12) -> list[str]:
    codes = [f"T{i:02}" for i in range(n)] + ["QHG", "QOP"]
    for c in codes:
        icb = c.startswith("Q")
        s.add(Organisation(ods_code=c, name=f"{c} & Partners NHS Trust" if not icb else f"NHS {c} ICB", slug=c.lower(), org_type="icb" if icb else "mh_trust", status="active"))
    s.flush()
    return codes


def test_share_is_of_pages_so_long_and_short_papers_compare(workspace):
    with session() as s:
        organisations(s, 2)
        paper(s, "T00", 10, 400, {"workforce": 40})
        paper(s, "T00", 100, 100, {"workforce": 10})
        paper(s, "T01", 10, 200, {"workforce": 60})
        paper(s, "T01", 100, 20, {"workforce": 20})  # a single item, all about one thing
        paper(s, "T01", 5, 50, {"finance": 50}, doc_type="annual_report")
    r = tracking.reading(get_engine(), ["board"])
    each = tracking.share(r, ["ods_code"], ["workforce", "finance"]).set_index(["ods_code", "theme"]).share
    assert each["T00", "workforce"] == 10 and each["T00", "finance"] == 0  # two terms on a page count once
    assert round(tracking.share(r, [], ["workforce"]).share.iloc[0], 2) == round(100 * 130 / 720, 2)
    assert tracking.reading(get_engine(), ["all"]).read.pages.sum() == 770
    moves = tracking.shifts(r, ["workforce", "finance"])
    assert set(moves.ods_code) == {"T00"} and moves.change.abs().max() == 0  # T01 held too few pages before to compare
    assert tracking.quarters(r, ["workforce"]).empty  # too few organisations to speak for boards in general


def test_change_and_peers(workspace):
    with session() as s:
        for i, code in enumerate(organisations(s)):
            paper(s, code, 20, 200, {"workforce": 20 + 2 * i})
            paper(s, code, 120, 200, {"workforce": 20})
    r = tracking.reading(get_engine(), ["board"])
    moves = tracking.shifts(r, ["workforce"])
    assert len(moves) == 14 and moves.change.iloc[0] == 13 and moves.change.iloc[-1] == 0
    typical = tracking.overall(moves).iloc[0]
    assert typical.previous == 10 and typical.recent == 16.5
    peers = tracking.against_peers(r, "T00", "mh_trust", ["workforce", "finance"]).set_index("theme")
    assert peers.share["workforce"] == 10 and peers.typical["workforce"] == 13 and peers.gap["finance"] == 0
    who = by_organisation(get_engine(), '"vacancy rate"')
    assert len(who) == 14 and set(who.share) == {100 * 2 / 400}


def test_a_difference_in_words():
    assert [tracking.way(a, b) for a, b in ((9.2, 8.0), (8.3, 8.0), (4.0, 5.0), (0.2, 0.0), (22.0, 21.0))] == ["up", "same", "down", "same", "same"]
    assert [tracking.times(a, b) for a, b in ((22, 10), (10, 9), (2, 5), (0.1, 0), (4, 0), (0, 3))] == ["2.2× typical", "about typical", "0.4× typical", "rarely mentioned", "others rarely do", "hardly mentioned"]


def test_every_layer_of_a_clickable_chart_states_its_scale():
    """One that does not leaves the whole chart blank in the browser, with nothing raised here."""
    rows = pd.DataFrame({"theme": ["a", "b"], "label": ["A", "B"], "share": [9.0, 2.0], "before": [5.0, 3.0], "way": ["up", "down"], "note": ["+4", "-1"]})
    for layer in charts.compare(rows, ["theme"], "Before").to_dict()["layer"]:
        x = layer["encoding"].get("x", {})
        assert "field" not in x or ("scale" in x and "axis" in x or x["field"] in ("before", "end")), layer


GEO = Path(__file__).parents[1] / "config" / "geo" / "icb-2026.geojson"


def test_the_map_has_every_board_and_says_what_a_click_opens():
    names = ["NHS Devon ICB", "NHS South East London Integrated Care Board"]
    areas = {drawing.key(n): {"name": n, "value": v, "shown": f"{v} <b>", "label": str(v), "go": f"org:{n[4]}"} for n, v in zip(names, (10, 90))}
    whole = drawing.england(GEO, areas, drawing.RAMP, 10, 90, chosen="devon")
    assert whole.count("<path") == 36 and whole.count("data-go") == 2 and whole.count(drawing.UNKNOWN) == 34
    assert "NHS Devon ICB: 10 &lt;b&gt;" in whole and "<b>" not in whole
    assert whole.count("<text") == 1 and whole.count("area chosen") == 1  # London's boards have no room for a figure
    london = drawing.england(GEO, areas, drawing.RAMP, 10, 90, london=True)
    assert 4 <= london.count("<path") <= 6 and "Devon" not in london
    assert drawing.england(GEO.with_name("none.json"), areas, drawing.RAMP, 0, 1) == ""


def test_colours_run_along_the_ramp():
    assert [drawing.shade(t, ("#000000", "#ffffff")) for t in (-1, 0, 0.5, 1, 2)] == ["#000000", "#000000", "#808080", "#ffffff", "#ffffff"]
    assert drawing.ink_on("#12217a") == "#ffffff" and drawing.ink_on("#cfdcff") == "#101426"
    assert drawing.spark([1.0], "#2b5cff") == "" and drawing.spark([0.0, 0.0, 2.0], "#2b5cff").count("<path") == 2


def test_a_quote_starts_at_its_sentence_or_bullet():
    assert tracking.clause("The plan is on track. • Remote care: the vacancy rate fell again", "vacancy rate") == "Remote care: the vacancy rate fell again"
    assert tracking.clause("Staffing was discussed. The vacancy rate fell", "vacancy rate") == "The vacancy rate fell"
    assert tracking.clause("a vacancy rate of 9%", "vacancy rate") == "a vacancy rate of 9%"


def test_a_search_over_time(workspace):
    with session() as s:
        for code in organisations(s, 2):
            paper(s, code, 10, 100, {})
            paper(s, code, 200, 50, {})
    qs = by_quarter(get_engine(), '"vacancy rate"')
    assert list(qs.share) == [2.0, 1.0] and set(qs.orgs) == {4}


def test_figures_and_names_as_people_read_them():
    assert [tracking.pct(v) for v in (0, 0.04, 0.5, 9.94, 9.96, 34.2)] == ["0%", "<0.1%", "0.5%", "9.9%", "10%", "34%"]
    assert tracking.short("Devon Partnership NHS Trust") == "Devon Partnership" and tracking.short("NHS Devon ICB") == "Devon ICB"
    assert tracking.trim("…ken words before the vacancy rate and bro…", "vacancy rate") == "words before the vacancy rate and …"
    long = tracking.trim("a " * 300 + "vacancy rate" + " b" * 300, "vacancy rate", 20)
    assert long.startswith("… a") and long.endswith("b …") and len(long) < 70
    same = tracking.names(pd.Series(["Devon NHS Trust", "Devon NHS Foundation Trust", "NHS Kent ICB"]))
    assert list(same) == ["Devon NHS Trust", "Devon NHS Foundation Trust", "Kent ICB"]  # never two alike


PAGES = re.findall(r"st\.Page\((\w+)", APP.read_text(encoding="utf-8"))


@pytest.fixture(params=["empty", "with papers"])
def data(request, workspace):
    st.cache_data.clear()  # the dashboard keeps query results for a few minutes; each test has its own database
    if request.param == "with papers":
        with session() as s:
            for i, code in enumerate(organisations(s)):
                for ago in (15, 75, 110, 200, 290):
                    paper(s, code, ago, 150, {"workforce": 10 + i, "quality_safety": 12, "finance": 5})
                for m in range(1, 8):
                    s.add(Metric(dataset="mhsds_history", ods_code=code, measure="MHS01", label="People in contact", period=f"2026-0{m}-28", value=1000 + 90 * i * m))
                s.flush()
                rebuild_signals(s, code, load_taxonomy())
    return request.param


@pytest.mark.parametrize("name", PAGES)
def test_every_page_draws(name, data):
    code = re.sub(rf"(st\.Page\({name}\b[^)]*)\)", r"\1, default=True)", re.sub(r",\s*default=True", "", APP.read_text(encoding="utf-8")), count=1)
    app = AppTest.from_string(code.replace("Path(__file__).parent", f"Path({str(APP.parent)!r})"), default_timeout=60).run()
    assert not app.exception, [e.value for e in app.exception]
    if data == "with papers" and name == "organisation":
        for view in ("Over time", "Evidence", "Signals", "Published figures", "Documents"):
            next(b for b in app.button_group if b.key == "org_view").set_value([view]).run()
            assert not app.exception, (view, [e.value for e in app.exception])
    assert settings.PRIVATE_DIR.name == "no-private-folder"
