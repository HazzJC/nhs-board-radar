"""The dashboard's charts. One look, defined once: thin marks, quiet axes, labels only where they help."""

from __future__ import annotations

import threading

import altair as alt
import pandas as pd

from .tracking import pct, short

SEQ = ["#dcebfc", "#9dc8f7", "#519ced", "#1f62c4", "#0e3d7e"]
LIGHT = {"surface": "#ffffff", "ink": "#14233a", "soft": "#5b6b82", "grid": "#e8ecf1", "axis": "#c3ccd8", "empty": "#d5dbe3",
         "main": "#257de0", "quiet": "#b4bfcd", "accent": "#f47230", "mid": "#f1f3f6", "seq": SEQ, "up": "#1f62c4", "down": "#c9402a"}
DARK = LIGHT | {"surface": "#101722", "ink": "#e6ebf2", "soft": "#9aa8bb", "grid": "#222e3f", "axis": "#3a4a61", "empty": "#263245",
                "main": "#4a95ea", "quiet": "#5d6d84", "accent": "#e76624", "mid": "#2b384b",
                "seq": ["#1a2f4d", "#1b4d8a", "#2a74cc", "#6aabf1", "#cce3fd"], "up": "#4a95ea", "down": "#e2604a"}


class _Colours(threading.local):
    """The colours in use. Each open browser tab draws in its own thread, and one can be light and another dark."""

    now = LIGHT

    def __getitem__(self, name: str):
        return self.now[name]


C = _Colours()


def use(dark: bool) -> None:
    C.now = DARK if dark else LIGHT
    alt.theme.register("board_radar", enable=True)(lambda: {"config": {
        "font": "Figtree, sans-serif", "view": {"stroke": None}, "background": "transparent",
        "axis": {"gridColor": C["grid"], "domainColor": C["axis"], "ticks": False, "labelColor": C["soft"], "titleColor": C["soft"],
                 "labelFontSize": 12, "titleFontSize": 12, "titleFontWeight": 500, "labelPadding": 8},
        "legend": {"labelColor": C["soft"], "titleColor": C["soft"], "labelFontSize": 12, "titleFontSize": 12, "titleFontWeight": 500},
        "text": {"color": C["ink"], "fontSize": 12},
        "scale": {"invalid": {"color": {"value": C["empty"]}}},  # nothing known is grey, not the shade for zero
    }})


def _names(col: pd.Series) -> pd.Series:
    """Short names, unless shortening would make two organisations look the same."""
    s = col.map(short)
    clash = pd.DataFrame({"s": s, "full": col}).groupby("s").full.transform("nunique") > 1
    return s.where(~clash, col)


def bars(df: pd.DataFrame, name: str, value: str, pick: str | None = None, unit: str = "of pages") -> alt.LayerChart:
    """Ranked bars with the figure at the tip."""
    d = df.assign(row=_names(df[name]), figure=df[value].map(pct))
    base = alt.Chart(d).encode(
        y=alt.Y("row:N", sort=None, title=None, axis=alt.Axis(labelLimit=260, domain=False, labelColor=C["ink"])),
        x=alt.X(f"{value}:Q", title=None, axis=None, scale=alt.Scale(domain=[0, max(float(d[value].max()) * 1.12, 0.1)])),
        tooltip=[alt.Tooltip(name, title="Organisation"), alt.Tooltip("figure", title=unit.capitalize())])
    marks = base.mark_bar(color=C["main"], size=14, cornerRadiusEnd=4)
    if pick:
        marks = marks.add_params(alt.selection_point(name="bar", fields=[pick]))
    return alt.layer(marks, base.mark_text(align="left", dx=6, color=C["soft"]).encode(text="figure:N")).properties(height=27 * len(d) + 8)


def trend(df: pd.DataFrame) -> alt.LayerChart:
    """Share of pages by quarter. The number of organisations behind each point sits under its date."""
    d = df.assign(when=[f"{q:%b} to {q + pd.DateOffset(months=2):%b %Y}" for q in df.quarter], figure=df.share.map(pct))
    d["tick"] = [f"{w}|{n} organisations" for w, n in zip(d.when, d.orgs)]
    base = alt.Chart(d).encode(
        x=alt.X("tick:O", sort=None, title=None, axis=alt.Axis(labelAngle=0, labelExpr="split(datum.label, '|')", grid=False, labelLimit=170)),
        y=alt.Y("share:Q", title=None, scale=alt.Scale(domainMin=0, nice=True), axis=alt.Axis(tickCount=4, labelExpr="datum.label + '%'", domain=False)),
        tooltip=[alt.Tooltip("when", title="Meetings in"), alt.Tooltip("figure", title="Of pages"), alt.Tooltip("orgs", title="Organisations")])
    ends = base.transform_window(n="row_number()").transform_joinaggregate(last="max(n)").transform_filter("datum.n == 1 || datum.n == datum.last")
    return alt.layer(
        base.mark_area(color=C["main"], opacity=0.1),
        base.mark_line(color=C["main"], strokeWidth=2),
        base.mark_point(filled=True, color=C["main"], size=80, opacity=1, stroke=C["surface"], strokeWidth=2),
        ends.mark_text(dy=-15, fontWeight=600, fontSize=13).encode(text="figure:N")).properties(height=250)


def dumbbell(df: pd.DataFrame, before: str, after: str, names: tuple[str, str]) -> alt.LayerChart:
    """One row per theme: a grey dot for the comparison, a coloured one for the figure that matters."""
    order = df.label.tolist()
    top = max(float(df[[before, after]].max().max()) * 1.05, 0.1)
    x = alt.Scale(domain=[0, top])
    y = alt.Y("label:N", sort=order, title=None, axis=alt.Axis(labelLimit=270, domain=False, labelColor=C["ink"], grid=False))
    long = pd.concat([df.assign(which=names[0], v=df[before]), df.assign(which=names[1], v=df[after])])
    long["figure"] = long.v.map(pct)
    lines = alt.Chart(df).mark_rule(strokeWidth=3, color=C["quiet"], opacity=0.7).encode(y=y, x=alt.X(f"{before}:Q", scale=x), x2=f"{after}:Q")
    dots = alt.Chart(long).mark_point(filled=True, size=115, opacity=1, stroke=C["surface"], strokeWidth=2).encode(
        y=y, x=alt.X("v:Q", scale=x, title=None, axis=alt.Axis(tickCount=5, labelExpr="datum.label + '%'", domain=False)),
        color=alt.Color("which:N", scale=alt.Scale(domain=list(names), range=[C["quiet"], C["main"]]), legend=None),
        tooltip=[alt.Tooltip("label", title="Theme"), alt.Tooltip("which", title="Period or group"), alt.Tooltip("figure", title="Of pages")])
    return alt.layer(lines, dots).properties(height=30 * len(df) + 20)


def moves(df: pd.DataFrame, pick: list[str]) -> alt.LayerChart:
    """Rises to the right, falls to the left, in percentage points."""
    d = df.assign(row=_names(df.organisation) + "  ·  " + df.label, figure=[f"{v:+.0f}" for v in df.change],
                  was=df.previous.map(pct), now=df.recent.map(pct), way=["Up" if v > 0 else "Down" for v in df.change])
    top = float(d.change.abs().max()) * 1.5
    base = alt.Chart(d).encode(
        y=alt.Y("row:N", sort=None, title=None, axis=alt.Axis(labelLimit=330, domain=False, labelColor=C["ink"], grid=False)),
        x=alt.X("change:Q", title=None, axis=alt.Axis(values=[0], labels=False, domain=False, gridColor=C["axis"]), scale=alt.Scale(domain=[-top, top])),
        tooltip=[alt.Tooltip("organisation", title="Organisation"), alt.Tooltip("label", title="Theme"), alt.Tooltip("was", title="3 months before"),
                 alt.Tooltip("now", title="Last 3 months")])
    marks = base.mark_bar(size=14, cornerRadiusEnd=4).encode(
        color=alt.Color("way:N", scale=alt.Scale(domain=["Up", "Down"], range=[C["up"], C["down"]]), legend=None)).add_params(
        alt.selection_point(name="move", fields=pick))
    up = base.transform_filter("datum.change > 0").mark_text(align="left", dx=6, color=C["soft"]).encode(text="figure:N")
    down = base.transform_filter("datum.change <= 0").mark_text(align="right", dx=-6, color=C["soft"]).encode(text="figure:N")
    return alt.layer(marks, up, down).properties(height=27 * len(d) + 8)


def strip(df: pd.DataFrame, order: list[str], flags: pd.DataFrame) -> alt.LayerChart:
    """Themes down the side, meetings along the top, darker for more of the pages. Flags raised sit in the first row."""
    meetings = sorted(set(df.meeting_date) | set(flags.meeting_date))[-10:]
    name = {m: f"{m.day} {m:%b}|{m:%Y}" for m in meetings}
    d = df[df.meeting_date.isin(meetings)].assign(col=lambda x: x.meeting_date.map(name), figure=lambda x: x.share.map(pct))
    f = flags[flags.meeting_date.isin(meetings)].assign(col=lambda x: x.meeting_date.map(name), label="Signals raised")
    rows, cols = ["Signals raised", *order], [name[m] for m in meetings]
    x = alt.X("col:O", sort=cols, title=None, scale=alt.Scale(domain=cols, paddingInner=0.04),
              axis=alt.Axis(orient="top", labelAngle=0, labelExpr="split(datum.label, '|')", domain=False, grid=False))
    y = alt.Y("label:N", sort=rows, title=None, scale=alt.Scale(domain=rows, paddingInner=0.1), axis=alt.Axis(labelLimit=280, domain=False, grid=False, labelColor=C["ink"]))
    top = max(float(d.share.max()) if len(d) else 1, 1)
    tip = [alt.Tooltip("label", title="Theme"), alt.Tooltip("meeting_date:T", title="Meeting", format="%-d %b %Y"), alt.Tooltip("figure", title="Of pages")]
    cell = alt.Chart(d).encode(x=x, y=y, tooltip=tip)
    dark_mode = C["surface"] == DARK["surface"]
    on_dark, on_light = ("#0b1f3a", "#e6ebf2") if dark_mode else ("#ffffff", "#14233a")
    size = {"width": alt.Step(150)} if len(cols) <= 5 else {}  # a few meetings should not be stretched into slabs
    return alt.layer(
        cell.mark_rect(cornerRadius=4).encode(color=alt.Color("share:Q", scale=alt.Scale(range=C["seq"], domain=[0, top]), legend=None)),
        cell.mark_text(fontSize=12).encode(text="figure:N", color=alt.condition(alt.datum.share > top * 0.55, alt.value(on_dark), alt.value(on_light))),
        alt.Chart(f).mark_point(filled=True, size=420, color=C["accent"], opacity=1).encode(x=x, y=y, tooltip=[alt.Tooltip("n", title="Signals"), alt.Tooltip("what", title="Including")]),
        alt.Chart(f).mark_text(fontSize=12, fontWeight=700, color="#ffffff").encode(x=x, y=y, text="n:N"),
    ).properties(height=33 * len(rows) + 40, **size)


def heat(df: pd.DataFrame, rows: list[str], cols: list[str]) -> alt.Chart:
    d = df.assign(figure=df.share.map(pct))
    return alt.Chart(d).mark_rect(cornerRadius=3).encode(
        x=alt.X("label:N", sort=cols, title=None, scale=alt.Scale(domain=cols, paddingInner=0.05),
                axis=alt.Axis(orient="top", labelAngle=-32, labelAlign="left", labelLimit=300, labelOverlap=False, domain=False, labelColor=C["ink"])),
        y=alt.Y("organisation:N", sort=rows, title=None, scale=alt.Scale(domain=rows, paddingInner=0.09),
                axis=alt.Axis(labelLimit=330, labelOverlap=False, domain=False, labelColor=C["ink"])),
        color=alt.Color("share:Q", scale=alt.Scale(range=C["seq"], domainMin=0),
                        legend=alt.Legend(title="Share of pages", orient="bottom", gradientLength=220, gradientThickness=10, labelExpr="datum.label + '%'")),
        tooltip=[alt.Tooltip("organisation", title="Organisation"), alt.Tooltip("label", title="Theme"), alt.Tooltip("figure", title="Of pages")],
    ).add_params(alt.selection_point(name="cell", fields=["ods_code", "theme"])).properties(height=230 + 27 * len(rows))  # the slanted names take the first part


def england(feats: list[dict], title: str, height: int, suffix: str = "", change: bool = False) -> alt.Chart:
    """The map of integrated care boards, shaded light to dark, or blue for up and red for down."""
    if change:
        top = max([abs(f["value"]) for f in feats if f["value"] is not None], default=1) or 1
        scale = alt.Scale(range=[C["down"], C["mid"], C["up"]], domain=[-top, 0, top], interpolate="rgb")
    else:
        scale = alt.Scale(range=C["seq"])
    legend = alt.Legend(title=title, orient="top-left", gradientLength=120, gradientThickness=9, labelExpr=f"datum.label + '{suffix}'", tickCount=3)
    return alt.Chart(alt.Data(values=feats)).mark_geoshape(stroke=C["surface"], strokeWidth=1.2, invalid=None).encode(
        color=alt.Color("value:Q", scale=scale, legend=legend),
        tooltip=[alt.Tooltip("organisation:N", title="Board"), alt.Tooltip("shown:N", title=title)],
    ).project(type="mercator").add_params(alt.selection_point(name="area", fields=["ods_code"])).properties(height=height)


def figures(df: pd.DataFrame, typical: str) -> alt.FacetChart:
    """Published figures over time: this organisation in colour, the middle of its peers in grey."""
    scale = alt.Scale(domain=["This organisation", typical], range=[C["main"], C["quiet"]])
    return alt.Chart(df).mark_line(strokeWidth=2).encode(
        x=alt.X("period:T", title=None, axis=alt.Axis(format="%b %y", labelAngle=0, tickCount=4, grid=False)),
        y=alt.Y("value:Q", title=None, scale=alt.Scale(zero=True), axis=alt.Axis(tickCount=3, domain=False)),
        color=alt.Color("who:N", scale=scale, legend=None),
        tooltip=[alt.Tooltip("label", title="Measure"), alt.Tooltip("who", title="Who"), alt.Tooltip("period:T", title="Month ending", format="%-d %b %Y"),
                 alt.Tooltip("value", format=",.0f", title="Value")],
    ).properties(width=430, height=130).facet(
        facet=alt.Facet("label:N", title=None, header=alt.Header(labelFontSize=12, labelAnchor="start", labelLimit=430, labelColor=C["ink"], labelFontWeight=600)),
        columns=2, spacing=28).resolve_scale(y="independent")
