"""The dashboard's charts. One look, defined once: thin marks, quiet axes, labels only where they help."""

from __future__ import annotations

import altair as alt
import pandas as pd

from .tracking import pct

C = {"surface": "#ffffff", "card": "#ffffff", "ink": "#101426", "soft": "#5a6378", "grid": "#e8ecf3", "axis": "#c5ccd9", "empty": "#dfe3ea", "line": "#e6eaf1",
     "main": "#2b5cff", "quiet": "#b3bccd", "same": "#8b96ad", "up": "#009b83", "down": "#f06a0a", "accent": "#f06a0a",
     "violet": "#c0379f", "green": "#009b83", "blue": "#2b5cff", "orange": "#f06a0a",
     "seq": ["#eaf0ff", "#cfdcff", "#8faeff", "#2b5cff", "#12217a"]}


def use() -> None:
    alt.theme.register("board_radar", enable=True)(lambda: {"config": {
        "font": "Bricolage Grotesque, sans-serif", "view": {"stroke": None}, "background": "transparent",
        "axis": {"gridColor": C["grid"], "domainColor": C["axis"], "ticks": False, "labelColor": C["soft"], "titleColor": C["soft"],
                 "labelFontSize": 12, "titleFontSize": 12, "titleFontWeight": 500, "labelPadding": 8},
        "legend": {"labelColor": C["soft"], "titleColor": C["soft"], "labelFontSize": 12, "titleFontSize": 12, "titleFontWeight": 500},
        "text": {"color": C["ink"], "fontSize": 12},
        "scale": {"invalid": {"color": {"value": C["empty"]}}},  # nothing known is grey, not the shade for zero
    }})


def trend(df: pd.DataFrame) -> alt.LayerChart:
    """Share of pages by quarter, one line per `who`, each named at its end. The organisations behind each point
    are counted under its date."""
    d = df.assign(when=[f"{q:%b} to {q + pd.DateOffset(months=2):%b %Y}" for q in df.quarter], figure=df.share.map(pct)).sort_values("quarter")
    n = d.groupby("when").orgs.max()
    d["tick"] = [f"{w}|{n[w]} organisations" for w in d.when]
    who = list(dict.fromkeys(d.who))
    ticks = d.tick.drop_duplicates().tolist()
    base = alt.Chart(d).encode(
        x=alt.X("tick:O", sort=ticks, title=None, scale=alt.Scale(type="point", padding=0.35), axis=alt.Axis(labelAngle=0, labelExpr="split(datum.label, '|')", grid=False, labelLimit=170, domainColor=C["axis"])),
        y=alt.Y("share:Q", title=None, scale=alt.Scale(domainMin=0, nice=True), axis=alt.Axis(tickCount=4, labelExpr="datum.label + '%'", domain=False)),
        color=alt.Color("who:N", scale=alt.Scale(domain=who, range=[C["main"], C["orange"], C["up"]][: len(who)]), legend=None),
        tooltip=[alt.Tooltip("who", title="Who"), alt.Tooltip("when", title="Meetings in"), alt.Tooltip("figure", title="Share of pages"), alt.Tooltip("orgs", title="Organisations")])
    layers = [base.mark_line(strokeWidth=3), base.mark_point(filled=True, size=95, opacity=1, stroke=C["card"], strokeWidth=2)]
    if len(who) == 1:
        fade = alt.Gradient(gradient="linear", stops=[alt.GradientStop(color=C["card"], offset=0), alt.GradientStop(color=C["main"], offset=1)], x1=1, x2=1, y1=1, y2=0)
        layers.insert(0, base.mark_area(color=fade, opacity=0.3).encode(color=alt.value(fade)))
    last = d.groupby("who", as_index=False).tail(1).assign(end=lambda x: x.figure if len(who) == 1 else x.who + "  " + x.figure)
    first = d.groupby("who", as_index=False).head(1)
    layers += [base.properties(data=last).mark_text(align="left", dx=12, fontWeight=600, fontSize=13).encode(text="end:N", color=alt.value(C["ink"])),
               base.properties(data=first).mark_text(dy=-16, fontWeight=600, fontSize=13).encode(text="figure:N", color=alt.value(C["ink"]))]
    return alt.layer(*layers).properties(height=280)


ARROWS = {"up": "triangle-up", "down": "triangle-down", "same": "stroke"}


def compare(df: pd.DataFrame, pick: list[str], reference: str) -> alt.LayerChart:
    """The dashboard's one way of comparing: a bar for now, a tick for what it is set against, and at the right
    an arrow with the difference in words. Needs label, share, before, way (up, down or same) and note.
    Names sit above their bars, so long ones are read in full and the bars keep the width."""
    d = df.assign(figure=df.share.map(pct), was=df.before.map(pct), end=df[["share", "before"]].max(axis=1))
    scale = alt.Scale(domain=[0, max(float(d.end.max()), 0.1)], range=[0, alt.ExprRef("max(width - 172, 40)")])
    base = alt.Chart(d).encode(
        y=alt.Y("label:N", sort=d.label.tolist(), title=None, axis=None),
        tooltip=[alt.Tooltip("label", title="Theme"), alt.Tooltip("figure", title="Share of pages"), alt.Tooltip("was", title=reference), alt.Tooltip("note", title="Difference")])
    ways = alt.Scale(domain=["up", "down", "same"], range=[C["up"], C["down"], C["soft"]])
    low = {"yOffset": 7}  # everything but the name sits in the lower half of the row
    return alt.layer(
        base.mark_text(align="left", baseline="middle", dy=-12, fontSize=13, color=C["ink"]).encode(x=alt.value(0), text="label:N"),
        base.mark_bar(size=13, cornerRadiusEnd=4, color=C["main"], **low).encode(x=alt.X("share:Q", title=None, axis=None, scale=scale)).add_params(
            alt.selection_point(name="row", fields=pick)),
        base.mark_tick(size=21, thickness=3, color=C["ink"], opacity=0.75, **low).encode(x=alt.X("before:Q", scale=scale)),
        base.mark_text(align="left", dx=9, fontSize=13, fontWeight=600, color=C["ink"], **low).encode(x=alt.X("end:Q", scale=scale), text="figure:N"),
        base.mark_point(filled=True, size=80, opacity=1, xOffset=-112, **low).encode(
            x=alt.value(alt.expr("width")), color=alt.Color("way:N", scale=ways, legend=None),
            shape=alt.Shape("way:N", scale=alt.Scale(domain=list(ARROWS), range=list(ARROWS.values())), legend=None)),
        base.mark_text(align="left", dx=-99, fontSize=12.5, color=C["soft"], **low).encode(x=alt.value(alt.expr("width")), text="note:N"),
    ).properties(height=50 * len(d))


def strip(df: pd.DataFrame, order: list[str], flags: pd.DataFrame) -> alt.LayerChart:
    """Themes down the side, meetings along the top, darker for more of the pages. Flags raised sit in the first row."""
    meetings = sorted(set(df.meeting_date) | set(flags.meeting_date))[-10:]
    name = {m: f"{m.day} {m:%b}|{m:%Y}" for m in meetings}
    d = df[df.meeting_date.isin(meetings)].assign(col=lambda x: x.meeting_date.map(name), figure=lambda x: x.share.map(pct))
    f = flags[flags.meeting_date.isin(meetings)].assign(col=lambda x: x.meeting_date.map(name), label="Signals raised")
    rows, cols = ["Signals raised", *order], [name[m] for m in meetings]
    x = alt.X("col:O", sort=cols, title=None, scale=alt.Scale(domain=cols, paddingInner=0.04),
              axis=alt.Axis(orient="top", labelAngle=0, labelExpr="split(datum.label, '|')", domain=False, grid=False, labelColor=C["ink"]))
    y = alt.Y("label:N", sort=rows, title=None, scale=alt.Scale(domain=rows, paddingInner=0.1), axis=alt.Axis(labelLimit=280, domain=False, grid=False, labelColor=C["ink"]))
    top = max(float(d.share.max()) if len(d) else 1, 1)
    tip = [alt.Tooltip("label", title="Theme"), alt.Tooltip("meeting_date:T", title="Meeting", format="%-d %b %Y"), alt.Tooltip("figure", title="Of pages")]
    cell = alt.Chart(d).encode(x=x, y=y, tooltip=tip)
    return alt.layer(
        cell.mark_rect(cornerRadius=4).encode(color=alt.Color("share:Q", scale=alt.Scale(range=C["seq"], domain=[0, top]), legend=None)),
        cell.mark_text(fontSize=12).encode(text="figure:N", color=alt.condition(alt.datum.share > top * 0.55, alt.value("#ffffff"), alt.value(C["ink"]))),
        alt.Chart(f).mark_point(filled=True, size=420, color=C["accent"], opacity=1).encode(x=x, y=y, tooltip=[alt.Tooltip("n", title="Signals"), alt.Tooltip("what", title="Including")]),
        alt.Chart(f).mark_text(fontSize=12, fontWeight=700, color="#ffffff").encode(x=x, y=y, text="n:N"),
    ).properties(height=33 * len(rows) + 40)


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
