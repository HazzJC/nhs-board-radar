"""Pictures the dashboard draws itself, as SVG: the map of integrated care boards, and small trends."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from html import escape
from itertools import pairwise
from pathlib import Path

RAMP = ("#cfdcff", "#8faeff", "#2b5cff", "#12217a")  # more is darker
SWING = ("#f06a0a", "#d3d8e2", "#009b83")  # less, the same, more
UNKNOWN = "#eceff5"
SMALL = 2600  # areas smaller than this, on a map 1,000 wide, have no room for a figure


def key(name: str) -> str:
    """A board's name without the parts that differ between the map's publisher and the organisation list."""
    return re.sub(r"[^a-z]", "", re.sub(r"\b(nhs|integrated care board|icb)\b", "", name.lower().replace("&", "and")))


@dataclass(frozen=True)
class Shape:
    key: str
    path: str
    box: tuple[float, float, float, float]  # of its largest part, so far islands do not shrink the map
    middle: tuple[float, float]
    size: float


def _point(p: list[float]) -> tuple[float, float]:
    return math.radians(p[0]), -math.log(math.tan(math.pi / 4 + math.radians(p[1]) / 2))


def _area(ring: list) -> tuple[float, float, float]:
    """(area, x of the middle, y of the middle)."""
    a = x = y = 0.0
    for (x0, y0), (x1, y1) in pairwise([*ring, ring[0]]):
        c = x0 * y1 - x1 * y0
        a, x, y = a + c / 2, x + (x0 + x1) * c / 6, y + (y0 + y1) * c / 6
    return (abs(a), x / a, y / a) if a else (0.0, *ring[0])


@lru_cache(maxsize=2)
def shapes(path: Path) -> tuple[Shape, ...]:
    """The outlines, 1,000 units wide. Points are snapped to a grid, the same for neighbours, so shared borders still meet."""
    if not path.exists():
        return ()
    feats = []
    for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        feats.append((key(f["properties"]["ICB26NM"]), [[_point(p) for p in poly[0]] for poly in polys]))
    main = [p for _, rings in feats for p in max(rings, key=lambda r: _area(r)[0])]
    left, top = min(p[0] for p in main), min(p[1] for p in main)
    scale = 1000 / (max(p[0] for p in main) - left)
    out = []
    for name, rings in feats:
        done = []
        for ring in rings:
            snapped = [(round((x - left) * scale), round((y - top) * scale)) for x, y in ring]
            kept = [p for i, p in enumerate(snapped) if i == 0 or p != snapped[i - 1]]
            if len(kept) > 3:
                done.append(kept)
        big = max(done, key=lambda r: _area(r)[0])
        done = [r for r in done if r is big or _area(r)[0] > 40]  # specks at this size
        size, x, y = _area(big)
        xs, ys = [p[0] for p in big], [p[1] for p in big]
        out.append(Shape(name, "".join("M" + "L".join(f"{a} {b}" for a, b in r) + "Z" for r in done), (min(xs), min(ys), max(xs), max(ys)), (x, y), size))
    return tuple(out)


def shade(t: float, stops: tuple[str, ...]) -> str:
    """The colour a share of the way along a ramp."""
    t = max(0.0, min(1.0, t)) * (len(stops) - 1)
    i = min(int(t), len(stops) - 2)
    a, b = ([int(c[j : j + 2], 16) for j in (1, 3, 5)] for c in stops[i : i + 2])
    return "#" + "".join(f"{round(x + (y - x) * (t - i)):02x}" for x, y in zip(a, b))


def ink_on(fill: str) -> str:
    """Text that can be read on a colour."""
    r, g, b = (int(fill[i : i + 2], 16) for i in (1, 3, 5))
    return "#101426" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"


def england(path: Path, areas: dict[str, dict], stops: tuple[str, ...], low: float, high: float, chosen: str | None = None, london: bool = False) -> str:
    """The map. Each area, by key, has a name, a value (or None), the value in words, a short label, and where a click goes.
    `london` draws only London, whose boards are too small to see on the whole map."""
    every = [s for s in shapes(path) if not london or "london" in s.key]
    if not every:
        return ""
    pad = 6 if london else 14
    x0, y0 = min(s.box[0] for s in every) - pad, min(s.box[1] for s in every) - pad
    w, h = max(s.box[2] for s in every) + pad - x0, max(s.box[3] for s in every) + pad - y0
    marks, labels = [], []
    for s in sorted(every, key=lambda s: s.key == chosen):  # the chosen one last, so its outline is on top
        a = areas.get(s.key) or {"name": "Not in the organisation list", "value": None, "shown": "", "go": ""}
        fill = UNKNOWN if a["value"] is None else shade((a["value"] - low) / ((high - low) or 1), stops)
        tip = f"{a['name']}: {a['shown']}" if a["shown"] else a["name"]
        go = f'data-go="{escape(a["go"])}" role="button" tabindex="0"' if a["go"] else ""
        marks.append(f'<path d="{s.path}" fill="{fill}" class="area{" chosen" if s.key == chosen else ""}" data-tip="{escape(tip)}" aria-label="{escape(tip)}" {go}/>')
        if a.get("label") and s.size > SMALL and not london:
            labels.append(f'<text x="{s.middle[0]:.0f}" y="{s.middle[1] + 9:.0f}" fill="{ink_on(fill)}" stroke="{fill}">{escape(a["label"])}</text>')
    return f'<svg class="england" viewBox="{x0:.0f} {y0:.0f} {w:.0f} {h:.0f}" role="group" aria-label="Map of integrated care boards">{"".join(marks)}{"".join(labels)}</svg>'


def spark(values: list[float], colour: str, width: int = 440, height: int = 104, ring: str = "#ffffff", line: float = 3, fill: float = 0.28) -> str:
    """A trend with no axes, for a card that gives the figures in words. It starts from zero."""
    if len(values) < 2:
        return ""
    top, edge = max(*values, 0.1) * 1.15, line + 4
    pts = [(i * (width - edge) / (len(values) - 1), height - 3 - v / top * (height - edge - 6)) for i, v in enumerate(values)]
    route, (x, y) = "L".join(f"{a:.1f} {b:.1f}" for a, b in pts), pts[-1]
    name = f"fade{abs(hash((tuple(values), colour, width))):x}"
    return (f'<svg class="spark" viewBox="0 0 {width} {height}" aria-hidden="true"><defs><linearGradient id="{name}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="{colour}" '
            f'stop-opacity="{fill}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/></linearGradient></defs><path d="M{route}L{x:.1f} {height}L{pts[0][0]:.1f} {height}Z" fill="url(#{name})"/>'
            f'<path d="M{route}" fill="none" stroke="{colour}" stroke-width="{line}" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{line + 2}" fill="{colour}" stroke="{ring}" stroke-width="2"/></svg>')
