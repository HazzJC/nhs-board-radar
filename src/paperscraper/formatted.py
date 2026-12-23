"""Turn a PDF page into readable Markdown: headings, bold lines, bullet lists and tables.

This is the version of a paper people and language models read, kept in document.md. Tagging and search use
the plain text. Each page is checked against its plain text: if formatting it lost words, the plain text is
used for that page instead.
"""

from __future__ import annotations

import inspect
import re
from collections import Counter
from functools import cache

_WORD = re.compile(r"[A-Za-z0-9£%]{2,}|\d")  # single letters are mostly bullets
_BULLET = re.compile(r"^\s*(?:[•●▪■◦‣∙·➢➤✓✔\uf0b7\uf0a7\uf0d8\uf0fc]|[o–-](?=\s))\s*")
_NUMBERED = re.compile(r"^\s*(\d{1,2}|[a-z]|[ivx]{1,4})[.)]\s+", re.IGNORECASE)
KEEP_WORDS = 0.97  # share of a page's words that must survive formatting
BIG_IMAGE = 0.08  # share of the page an image must cover before its text is read
_BOLD = 16  # PyMuPDF's flag for a bold font


def words(text: str) -> Counter:
    return Counter(w.lower() for w in _WORD.findall(text))


def lost(plain: str, formatted: str) -> float:
    """Share of the plain text's words that are missing from the formatted version."""
    want, have = words(plain), words(formatted)
    total = sum(want.values())
    return sum((want - have).values()) / total if total else 0.0


def big_images(page) -> list:
    """The areas of images large enough to be worth reading: charts, scanned tables, screenshots."""
    import pymupdf

    whole = abs(page.rect) or 1
    areas = [pymupdf.Rect(i["bbox"]) & page.rect for i in page.get_image_info()]
    return [a for a in areas if not a.is_empty and abs(a) / whole >= BIG_IMAGE]


def around(areas: list) -> tuple[float, float, float, float]:
    """The smallest area holding all of these."""
    return min(a.x0 for a in areas), min(a.y0 for a in areas), max(a.x1 for a in areas), max(a.y1 for a in areas)


def new_lines(plain: str, seen: str) -> list[str]:
    """Lines recognised in an image that say something the page's own text does not."""
    have = {w for w in words(plain) if len(w) > 2}
    out = []
    for line in seen.splitlines():
        found = [w for w in words(line) if len(w) > 2 and w.isalpha()]
        if found and sum(w not in have for w in found) >= 0.6 * len(found):
            out.append(line.strip())
    return out if len(words(" ".join(out))) >= 5 else []  # a logo or a stray label is not worth recording


def body_size(doc) -> float:
    """The font size most of the document is set in, judged from pages spread through it."""
    sizes: Counter = Counter()
    for i in range(0, len(doc), max(1, len(doc) // 12)):
        for b in doc[i].get_text("dict", flags=0)["blocks"]:
            for line in b.get("lines", []):
                for s in line["spans"]:
                    sizes[round(s["size"] * 2) / 2] += len(s["text"].strip())
    return sizes.most_common(1)[0][0] if sizes else 11.0


@cache
def _no_layout_model() -> dict:
    """Recent versions of PyMuPDF run a neural layout model on each page before looking for tables. Ruled tables
    do not need it, and it makes several processes at once slower than one. Older versions have no such option."""
    import pymupdf.table

    return {"use_layout": False} if "use_layout" in inspect.signature(pymupdf.table.find_tables).parameters else {}


def _tables(page) -> list[tuple[object, str]]:
    """(area, Markdown) for each ruled table on the page."""
    import pymupdf

    if len(page.get_cdrawings()) < 4:  # finding tables is slow, and a table without ruled lines is not recognised anyway
        return []
    found = page.find_tables(strategy="lines_strict", **_no_layout_model()).tables
    all_words = page.get_text("words") if found else []
    out = []
    for t in found:
        cells = [[pymupdf.Rect(c) if c else None for c in row.cells] for row in t.rows]
        text = [["" for _ in row] for row in cells]
        # Each word goes to the cell its middle falls in, in reading order, so nothing is split or reordered.
        for w in all_words:
            mid = pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
            spot = next(((i, j) for i, row in enumerate(cells) for j, c in enumerate(row) if c and mid in c), None)
            if spot:
                text[spot[0]][spot[1]] += f" {w[4]}"
        rows = [[c.strip().replace("|", "\\|") for c in row] for row in text]
        used = [i for i in range(max(map(len, rows), default=0)) if any(i < len(r) and r[i] for r in rows)]
        rows = [[r[i] if i < len(r) else "" for i in used] for r in rows if any(r)]
        if len(rows) < 2 or len(used) < 2:
            continue
        lines = ["| " + " | ".join(r) + " |" for r in rows]
        lines.insert(1, "|" + " --- |" * len(used))
        out.append((pymupdf.Rect(t.bbox), "\n".join(lines)))
    return out


def _line(line: dict, body: float) -> tuple[str, int, bool]:
    """(text, heading level or 0, whole line bold)"""
    spans = [s for s in line["spans"] if s["text"].strip()]
    text = re.sub(r"\s+", " ", "".join(s["text"] for s in line["spans"])).strip()
    if not spans or not text:
        return "", 0, False
    size = max(s["size"] for s in spans)
    bold = all(s["flags"] & _BOLD or "bold" in s["font"].lower() for s in spans)
    level = 0
    if len(text) <= 120 and re.search(r"[A-Za-z]{2}", text):
        level = 3 if size >= body * 1.5 else 4 if size >= body * 1.18 else 0
    return text, level, bold


def page_markdown(page, plain: str, body: float) -> str:
    """One page as Markdown, or its plain text if formatting would lose any of it."""
    import pymupdf

    try:
        tables = _tables(page)
        parts: list[tuple[float, float, str]] = [(area.y0, area.x0, md) for area, md in tables]
        for b in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
            out: list[str] = []
            joins = False  # whether the next line carries on the same paragraph
            for ln in b.get("lines", []):
                mid = pymupdf.Point((ln["bbox"][0] + ln["bbox"][2]) / 2, (ln["bbox"][1] + ln["bbox"][3]) / 2)
                if any(mid in area for area, _ in tables):
                    continue
                text, level, bold = _line(ln, body)
                if not text:
                    continue
                bullet = _BULLET.match(text)
                if level:
                    out.append(f"{'#' * level} {text}")
                    joins = False
                elif bullet:
                    out.append(f"- {text[bullet.end():]}")
                    joins = True
                elif _NUMBERED.match(text) or not joins:
                    out.append(f"**{text}**" if bold and len(text) <= 120 else text)
                    joins = not (bold and len(text) <= 120)
                else:
                    out[-1] += f" {text}"
            if out:
                parts.append((b["bbox"][1], b["bbox"][0], "\n\n".join(out)))
        parts.sort(key=lambda p: (round(p[0] / 4), p[1]))
        text = re.sub(r"\n{3,}", "\n\n", "\n\n".join(p[2] for p in parts)).replace("\x00", "").strip()
        return text if lost(plain, text) <= 1 - KEEP_WORDS else plain
    except Exception:  # an odd page is worth more unformatted than lost
        return plain
