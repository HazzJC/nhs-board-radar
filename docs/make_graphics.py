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

FACTS = [("83", "organisations followed", BLUE), ("80,000", "pages read and searchable", GREEN), ("0", "pages sent to an AI service", ORANGE)]
for i, (num, label, col) in enumerate(FACTS):
    x = 40 + i * 380
    s += f'<g transform="translate({x} 438)"><rect width="360" height="70" rx="12" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>'
    s += t(24, 36, num, 26, col, 700) + t(24, 57, label, 13.5, MUTED) + "</g>\n"
s += "</svg>\n"
(OUT / "how-it-works.svg").write_text(s)

# ------------------------------------------------------------------ 2. sample output
W, H, DUR = 1200, 640, 14
s = head(W, H, "Sample output",
         "An illustration of the dashboard: a ranked list of organisations with scores and reasons, and a briefing for one "
         "organisation with its signals and a tagged excerpt linking to the page of the board paper. The data is illustrative.")
s += t(48, 62, "What you get", 30, TEXT, 700)
s += t(48, 92, "A ranked list of who to read first, and a briefing that takes you to the exact page.", 16, MUTED)


def grow(width, begin):
    return (f'<animate attributeName="width" values="0;{width};{width};0" keyTimes="0;0.07;0.97;1" dur="{DUR}s" '
            f'begin="{begin}s" repeatCount="indefinite" calcMode="spline" keySplines="0.2 0.8 0.2 1;0 0 1 1;0.4 0 1 1"/>')


def appear(begin, hold_to=0.97):
    a = round(begin / DUR, 3)
    b = round(a + 0.03, 3)
    return f'<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;{a};{b};{hold_to};1" dur="{DUR}s" repeatCount="indefinite"/>'


# left: ranked list
s += f'<g transform="translate(40 124)"><rect width="640" height="456" rx="14" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>'
s += t(24, 38, "Who to look at first", 18, TEXT, 700) + t(616, 38, "This week", 13, MUTED, 400, "end")
s += t(24, 72, "RANK", 11, MUTED, 600) + t(74, 72, "ORGANISATION", 11, MUTED, 600) + t(340, 72, "SCORE", 11, MUTED, 600) + t(462, 72, "WHY", 11, MUTED, 600)
s += f'<line x1="24" y1="84" x2="616" y2="84" stroke="{LINE}"/>'
ROWS = [
    ("1", "Northshire Partnership NHS FT", 98, "Product named", VIOLET),
    ("2", "Eastvale and Marlow ICB", 93, "Opportunity window", GREEN),
    ("3", "Thornbury Mental Health NHS FT", 91, "Attention rising", BLUE),
    ("4", "Calder and Wyre ICB", 86, "Bed pressure", ORANGE),
    ("5", "Ashdown Healthcare NHS FT", 84, "Safety scrutiny", ORANGE),
    ("6", "Fenland and Ouse ICB", 79, "New focus", BLUE),
]
for i, (rank, org, score, why, col) in enumerate(ROWS):
    y = 118 + i * 56
    if i == 0:
        s += f'<rect x="12" y="{y - 28}" width="616" height="48" rx="8" fill="{DIM}" opacity="1">{appear(3.2)}</rect>'
    s += t(40, y, rank, 15, MUTED, 600, "middle") + t(74, y, org, 15, TEXT, 600 if i == 0 else 400)
    s += f'<rect x="340" y="{y - 11}" width="90" height="9" rx="4.5" fill="{DIM}"/>'
    s += f'<rect x="340" y="{y - 11}" width="{round(0.9 * score)}" height="9" rx="4.5" fill="{BLUE}">{grow(round(0.9 * score), round(0.4 + i * 0.25, 2))}</rect>'
    s += t(438, y - 2, str(score), 13, TEXT, 600)
    wch = round(7.6 * len(why) + 26)
    s += f'<g opacity="1">{appear(1.6 + i * 0.25)}<rect x="462" y="{y - 17}" width="{wch}" height="24" rx="12" fill="{col}" fill-opacity="0.16" stroke="{col}" stroke-opacity="0.5"/>'
    s += t(462 + wch / 2, y, why, 12.5, col, 600, "middle") + "</g>"
s += "</g>\n"

# right: briefing
s += f'<g transform="translate(700 124)"><rect width="460" height="456" rx="14" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>'
s += f'<g opacity="1">{appear(3.6)}'
s += t(24, 38, "Northshire Partnership NHS FT", 18, TEXT, 700) + t(24, 60, "Mental health trust  ·  Latest board paper 4 Nov 2026", 12.5, MUTED)
for j, (label, val) in enumerate([("Priority rank", "1 of 47"), ("Signals", "6"), ("Papers read", "12")]):
    x = 24 + j * 142
    s += f'<rect x="{x}" y="78" width="128" height="62" rx="10" fill="{BG}" stroke="{LINE}"/>' + t(x + 14, 100, label, 11.5, MUTED) + t(x + 14, 128, val, 21, TEXT, 700)
s += "</g>"
s += f'<g opacity="1">{appear(4.6)}' + t(24, 172, "Timeline", 13, MUTED, 600)
for r, (lab, col) in enumerate([("Signals", ORANGE), ("Inpatient flow", BLUE), ("Digital", BLUE)]):
    y = 194 + r * 24
    s += t(132, y + 4, lab, 11.5, MUTED, 400, "end") + f'<line x1="144" y1="{y}" x2="436" y2="{y}" stroke="{LINE}"/>'
    for c, size in enumerate([[0, 6, 0, 7], [6, 9, 7, 12], [4, 5, 8, 10]][r]):
        if not size:
            continue
        cx = 176 + c * 76
        s += (f'<path d="M{cx} {y - size} L{cx + size} {y} L{cx} {y + size} L{cx - size} {y} Z" fill="{col}"/>' if r == 0
              else f'<circle cx="{cx}" cy="{y}" r="{size}" fill="{col}" fill-opacity="0.85"/>')
for c, m in enumerate(["Aug", "Sep", "Oct", "Nov"]):
    s += t(176 + c * 76, 272, m, 11, MUTED, 400, "middle")
s += "</g>"
s += f'<g opacity="1">{appear(5.8)}<rect x="24" y="292" width="412" height="140" rx="10" fill="{BG}" stroke="{LINE}"/>'
s += f'<rect x="38" y="306" width="112" height="22" rx="11" fill="{BLUE}" fill-opacity="0.16" stroke="{BLUE}" stroke-opacity="0.5"/>' + t(94, 321, "Inpatient flow", 12, BLUE, 600, "middle")
s += f'<rect x="158" y="306" width="118" height="22" rx="11" fill="{VIOLET}" fill-opacity="0.16" stroke="{VIOLET}" stroke-opacity="0.5"/>' + t(217, 321, "out of area  ×4", 12, VIOLET, 600, "middle")
s += t(422, 321, "Open at page 87  ›", 12.5, BLUE, 600, "end")
s += t(38, 353, f"…spend on <tspan font-weight=\"700\" fill=\"{ORANGE}\">out of area placements</tspan> rose again", 13.5, TEXT)
s += t(38, 374, "this quarter. The Board asked for options to support", 13.5, TEXT)
s += t(38, 395, "people at home and reduce avoidable admissions…", 13.5, TEXT)
s += t(38, 419, "Board of Directors, public papers, 4 Nov 2026", 11.5, MUTED) + "</g>"
s += "</g>\n"
s += t(600, 612, "Illustrative data. Organisation names and figures are made up for this picture.", 13, MUTED, 400, "middle")
s += "</svg>\n"
(OUT / "sample-output.svg").write_text(s)
print("written")
