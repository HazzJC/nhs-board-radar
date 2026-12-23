"""Builds the two animated README graphics. Animation is SMIL, so it plays when GitHub shows the file as an image.
The un-animated attribute values are a complete picture, for viewers that do not animate."""
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
BG, CARD, LINE, TEXT, MUTED = "#0d1b2a", "#13263b", "#25405e", "#e8eef5", "#8fa6bf"
BLUE, GREEN, ORANGE, VIOLET, DIM = "#4da3ff", "#3ecf8e", "#f5a524", "#a78bfa", "#1b3350"
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"


def t(x, y, s, size=14, fill=TEXT, weight=400, anchor="start", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}" {extra}>{s}</text>'


def head(w, h, title, desc):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-labelledby="t d" font-family="{FONT}">\n<title id="t">{title}</title>\n<desc id="d">{desc}</desc>\n'
            f'<rect width="{w}" height="{h}" rx="18" fill="{BG}"/>\n')


def pulse(begin, dur, on=0.2):
    """Opacity that is 1 for one slot of the loop."""
    a, b = 0.03, on - 0.03
    return (f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;{a};{b};{on};1" dur="{dur}s" '
            f'begin="{begin}s" repeatCount="indefinite"/>')


# ------------------------------------------------------------------ 1. how it works
W, H, DUR = 1200, 540, 12.5
STAGES = [
    ("Find", ["Reads each organisation's", "board papers page"], BLUE),
    ("Download", ["Fetches what is new,", "one request per site"], BLUE),
    ("Read", ["Turns every PDF into", "text, page by page"], BLUE),
    ("Tag", ["Matches each page", "against your themes"], GREEN),
    ("Summarise", ["Scores, signals and", "a ranked weekly list"], ORANGE),
]
ICONS = [
    '<circle cx="-4" cy="-4" r="13" fill="none" stroke="{c}" stroke-width="3.5"/><line x1="6" y1="6" x2="17" y2="17" stroke="{c}" stroke-width="3.5" stroke-linecap="round"/>',
    '<path d="M0 -18 V6 M-9 -3 L0 7 L9 -3" fill="none" stroke="{c}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M-16 10 V17 H16 V10" fill="none" stroke="{c}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>',
    '<rect x="-13" y="-18" width="26" height="36" rx="3" fill="none" stroke="{c}" stroke-width="3"/><path d="M-7 -8 H7 M-7 0 H7 M-7 8 H3" stroke="{c}" stroke-width="2.5" stroke-linecap="round"/>',
    '<rect x="-13" y="-18" width="26" height="36" rx="3" fill="none" stroke="{m}" stroke-width="3"/><rect x="-8" y="-11" width="16" height="5" rx="2" fill="{c}"/><rect x="-8" y="-2" width="11" height="5" rx="2" fill="' + ORANGE + '"/><rect x="-8" y="7" width="14" height="5" rx="2" fill="' + VIOLET + '"/>',
    '<path d="M-16 16 H16" stroke="{m}" stroke-width="2.5" stroke-linecap="round"/><rect x="-13" y="-2" width="7" height="15" rx="2" fill="{c}"/><rect x="-3.5" y="-16" width="7" height="29" rx="2" fill="{c}"/><rect x="6" y="-9" width="7" height="22" rx="2" fill="{c}"/>',
]
s = head(W, H, "How NHS Board Radar works",
         "Five stages: find the board papers page, download new papers, read them page by page, tag pages against themes, "
         "and summarise into scores, signals and a ranked list. Everything runs on your own machine.")
s += t(48, 62, "How it works", 30, TEXT, 700)
s += t(48, 92, "From an NHS organisation's website to a ranked list of who to read first. Every step runs on your own machine.", 16, MUTED)
slot = 1 / len(STAGES)
for i, (name, lines, col) in enumerate(STAGES):
    x = 40 + i * 230
    begin = round(i * DUR * slot, 2)
    s += f'<g transform="translate({x} 128)">'
    s += f'<rect width="200" height="168" rx="14" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>'
    s += f'<rect width="200" height="168" rx="14" fill="none" stroke="{col}" stroke-width="3" opacity="{1 if i == 0 else 0}">{pulse(begin, DUR, slot)}</rect>'
    s += f'<circle cx="28" cy="30" r="14" fill="{DIM}"/>' + t(28, 35, str(i + 1), 14, TEXT, 700, "middle")
    s += f'<g transform="translate(100 62)">{ICONS[i].format(c=col, m=MUTED)}</g>'
    s += t(100, 112, name, 19, TEXT, 700, "middle")
    s += t(100, 135, lines[0], 13, MUTED, 400, "middle") + t(100, 152, lines[1], 13, MUTED, 400, "middle")
    s += "</g>\n"
    if i < len(STAGES) - 1:
        ax = x + 200
        s += f'<path d="M{ax + 6} 212 H{ax + 22} M{ax + 16} 206 L{ax + 23} 212 L{ax + 16} 218" fill="none" stroke="{MUTED}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>\n'

# the track the papers travel along
TY, X0, X1 = 362, 140, 1060
s += f'<line x1="{X0}" y1="{TY}" x2="{X1}" y2="{TY}" stroke="{LINE}" stroke-width="2" stroke-dasharray="2 9" stroke-linecap="round"/>\n'
for i in range(5):
    s += f'<circle cx="{140 + i * 230}" cy="{TY}" r="5" fill="{BG}" stroke="{MUTED}" stroke-width="2"/>'
s += "\n" + t(X0, TY + 44, "NHS websites", 13, MUTED, 600, "middle") + t(X1, TY + 44, "Your dashboard", 13, MUTED, 600, "middle")
for k in range(3):
    begin = -round(k * DUR / 3, 2)
    static_x = [X0 + 230, X0 + 690, X0 + 460][k]
    tagged = 1 if static_x >= X0 + 690 else 0
    s += f'<g transform="translate({static_x} {TY})">'
    s += f'<animateTransform attributeName="transform" type="translate" values="{X0} {TY};{X1} {TY}" dur="{DUR}s" begin="{begin}s" repeatCount="indefinite"/>'
    s += f'<g opacity="1"><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.04;0.96;1" dur="{DUR}s" begin="{begin}s" repeatCount="indefinite"/>'
    s += f'<rect x="-11" y="-30" width="22" height="28" rx="3" fill="{TEXT}"/>'
    s += f'<path d="M-6 -23 H6 M-6 -17 H6 M-6 -11 H2" stroke="{MUTED}" stroke-width="2" stroke-linecap="round"/>'
    s += f'<g opacity="{tagged}"><animate attributeName="opacity" values="0;0;1;1" keyTimes="0;0.72;0.76;1" dur="{DUR}s" begin="{begin}s" repeatCount="indefinite"/>'
    s += f'<rect x="-7" y="-25" width="14" height="4" rx="1.5" fill="{GREEN}"/><rect x="-7" y="-19" width="10" height="4" rx="1.5" fill="{ORANGE}"/><rect x="-7" y="-13" width="12" height="4" rx="1.5" fill="{VIOLET}"/></g>'
    s += "</g></g>\n"

FACTS = [("83", "organisations followed", BLUE), ("100,000", "pages read and searchable", GREEN), ("0", "pages sent to an AI service", ORANGE)]
for i, (num, label, col) in enumerate(FACTS):
    x = 40 + i * 380
    s += f'<g transform="translate({x} 438)"><rect width="360" height="70" rx="12" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>'
    s += t(24, 36, num, 26, col, 700) + t(24, 57, label, 13.5, MUTED) + "</g>\n"
s += "</svg>\n"
(OUT / "how-it-works.svg").write_text(s)
print("written")
