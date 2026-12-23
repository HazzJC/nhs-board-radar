"""The on-disk corpus: one folder per document, laid out so a person or an LLM can pick it up cold."""

from __future__ import annotations

import csv
import gzip
import json
import re
import shutil
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from . import settings
from .analyse import Taxonomy, load_taxonomy, score
from .doctypes import load_doctypes
from .extract import OCR_MIN_CHARS, Extracted
from .models import Document, Mention, Organisation, Page, Signal

CORPUS_README = """\
# Board paper corpus

Public board papers from NHS mental health trusts and integrated care boards (ICBs) in England,
collected by NHS Board Radar. Everything here is generated; do not edit by hand.

## Layout

```
<ODS code>-<organisation>/
  README.md                     organisation profile: themes, signals, index of papers
  <meeting date>-<title>-d<id>/
    source.pdf | source.docx    the paper exactly as published (older ones may have been removed to
                                save space: `original_removed` in metadata.json gives the date)
    document.md                 full text with headings, lists and tables; `<!-- page N -->` marks each page
                                of the source, with a link that opens the published paper at that page
    pages.json.gz               the same text without formatting, as used for tagging and search
    metadata.json               organisation, meeting date, source URL, hash, themes found
    mentions.md                 excerpts that matched a theme, grouped by theme, with page numbers
```

`undated-...` folders are papers whose meeting date could not be worked out. Folders for documents
other than board papers carry their type after the date (`2026-03-31-annual-report-...`); for those
the date is the end of the year the document covers, not a meeting.

## Reading a paper

- Page numbers everywhere refer to pages of the original PDF (`source.pdf` where it has been kept), so any claim can be
  checked at source.
- `## headings` inside `document.md` come from the PDF's bookmarks and usually mark agenda items. Smaller
  headings are judged from the size of the type. "Text in an image" was read from a picture and may have errors.
- `metadata.json > themes` lists each theme with a score, the number of mentions and the pages.
  Themes and their terms are defined in the project's themes file (`taxonomy.yaml`).
- Scores are keyword counts with weights. They show where to look; they are not a judgement.
- `pages_without_text` counts scanned pages that have no text layer and were not read.

## Giving papers to Claude

Start with `mentions.md` to see why a paper was flagged, then attach `document.md` (or only the
pages listed in `metadata.json`) for the full context. Useful prompts:

{prompts}

`papers pack --org <ODS code> --theme <theme> --since <date>` builds a ready-made bundle of the
relevant pages across several papers.

## Licence

Copyright in each paper stays with the publishing organisation. This corpus is for internal
analysis: link to the source and quote short extracts; do not republish the papers.
"""


def slug(text: str, n: int = 50) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n].strip("-") or "paper"


def doc_folder_name(doc: Document) -> str:
    stamp = doc.meeting_date.isoformat() if doc.meeting_date else "undated"
    kind = "" if (doc.doc_type or "board") == "board" else f"{doc.doc_type.replace('_', '-')}-"
    return f"{stamp}-{kind}{slug(doc.title)}-d{doc.id}"


def doc_dir(doc: Document) -> Path:
    return settings.CORPUS_DIR / doc.path


# Used when the themes file has no `about: prompts:` of its own.
PROMPTS = (
    "Using only the attached board paper, summarise what the organisation says about <topic>: scale, cost, causes, and what it "
    "plans to do. Cite page numbers.",
    "List every risk, incident theme or regulator concern in this paper that relates to <topic>. Quote the text and give the page.",
    "Compare the attached papers from <first date> and <last date>. What has changed in how the board talks about <topic>?",
    "From this paper, who are the named executives responsible for <topic>, and what have they committed to and by when?",
)


def write_corpus_readme() -> None:
    settings.CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    prompts = load_taxonomy().about.get("prompts") or PROMPTS
    (settings.CORPUS_DIR / "README.md").write_text(CORPUS_README.replace("{prompts}", "\n".join(f'- "{p}"' for p in prompts)))


def write_document(doc: Document, org: Organisation, ex: Extracted) -> None:
    folder = doc_dir(doc)
    folder.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# {doc.title}",
        "",
        f"- Organisation: {org.name} ({org.ods_code})",
        f"- Meeting date: {doc.meeting_date.isoformat() if doc.meeting_date else 'unknown'}",
        f"- Type: {load_doctypes().label(doc.doc_type)} ({doc.kind})",
        f"- Source: {doc.url}",
        f"- Pages: {len(ex.pages)}",
        "",
        "---",
    ]
    for i, text in enumerate(ex.markdown or ex.pages, start=1):
        lines += ["", f"<!-- page {i} -->"]
        if link := page_url(doc, i):
            lines.append(f"[Page {i} of the original]({link})")
        if i in ex.sections:
            lines += ["", f"## {ex.sections[i]}"]
        lines += ["", text or "_(no text on this page)_"]
    (folder / "document.md").write_text("\n".join(lines) + "\n")
    save_text(folder, ex)
    write_metadata(doc, org, ex.sections, {})


def write_metadata(doc: Document, org: Organisation, sections: dict[int, str] | None, themes: dict) -> None:
    path = doc_dir(doc) / "metadata.json"
    if sections is None and path.exists():
        sections_out = json.loads(path.read_text()).get("sections", [])
    else:
        sections_out = [{"page": p, "title": t} for p, t in sorted((sections or {}).items())]
    meta = {
        "document_id": doc.id,
        "organisation": {"ods_code": org.ods_code, "name": org.name, "type": org.org_type, "icb": org.icb_name},
        "title": doc.title,
        "kind": doc.kind,
        "doc_type": doc.doc_type or "board",
        "meeting_date": doc.meeting_date.isoformat() if doc.meeting_date else None,
        "meeting_date_from": doc.date_source,
        "source_url": doc.url,
        "listing_url": doc.listing_url,
        "sha256": doc.sha256,
        "bytes": doc.bytes,
        "version": doc.version,
        "fetched_at": doc.fetched_at.isoformat(timespec="seconds") if doc.fetched_at else None,
        "page_count": doc.page_count,
        "pages_without_text": doc.ocr_pages,
        "original_removed": doc.original_removed.date().isoformat() if doc.original_removed else None,
        "files": {"source": f"source.{doc.file_ext}", "text": "document.md", "mentions": "mentions.md", "plain_text": SAVED},
        "themes": themes,
        "sections": sections_out,
    }
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")


def saved_themes(doc: Document) -> dict:
    path = doc_dir(doc) / "metadata.json"
    return json.loads(path.read_text()).get("themes", {}) if path.exists() else {}


SAVED = "pages.json.gz"


def save_text(folder: Path, ex: Extracted) -> None:
    """Keep the exact text that tagging and search use beside the formatted version. It is small, and with it
    the database can be rebuilt quickly and without the original file."""
    data = {"pages": ex.pages, "sections": ex.sections, "unread_images": ex.unread_images}
    part = folder / f"{SAVED}.part"
    with gzip.open(part, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    part.replace(folder / SAVED)


def saved_text(folder: Path) -> Extracted | None:
    """What `save_text` kept, or None if this paper was filed before it did."""
    try:
        with gzip.open(folder / SAVED, "rt", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    pages = data["pages"]
    return Extracted(pages, {int(k): v for k, v in data["sections"].items()}, sum(1 for p in pages if len(p) < OCR_MIN_CHARS),
                     unread_images=data.get("unread_images", 0))


def page_url(doc: Document, page_no: int) -> str | None:
    """The paper on the publisher's site, opened at a page. Only PDFs have pages a link can point at."""
    if doc.file_ext != "pdf" or not doc.url.startswith("http"):
        return None
    return f"{doc.url}#page={page_no}".replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def theme_summary(mentions: list[Mention]) -> dict:
    out: dict[str, dict] = {}
    for m in mentions:
        t = out.setdefault(m.theme, {"score": 0.0, "mentions": 0, "pages": set(), "terms": defaultdict(int)})
        t["score"] += score(m.count, m.weight)
        t["mentions"] += m.count
        t["pages"].add(m.page_no)
        t["terms"][m.term] += m.count
    return {
        k: {
            "score": round(v["score"], 1),
            "mentions": v["mentions"],
            "pages": sorted(v["pages"]),
            "terms": dict(sorted(v["terms"].items(), key=lambda kv: -kv[1])),
        }
        for k, v in sorted(out.items(), key=lambda kv: -kv[1]["score"])
    }


def write_mentions(doc: Document, org: Organisation, mentions: list[Mention], tax: Taxonomy) -> dict:
    themes = theme_summary(mentions)
    lines = [
        f"# Theme mentions: {doc.title}",
        "",
        f"{org.name} · meeting {doc.meeting_date.isoformat() if doc.meeting_date else 'date unknown'} · "
        f"[source]({doc.url})",
        "",
        "Excerpts that matched a theme keyword. Page numbers refer to the source file.",
    ]
    if not themes:
        lines += ["", "_No theme keywords were found in this paper._"]
    by_theme: dict[str, list[Mention]] = defaultdict(list)
    for m in mentions:
        by_theme[m.theme].append(m)
    for key, summary in themes.items():
        theme = tax.themes.get(key)
        lines += ["", f"## {theme.label if theme else key}", ""]
        if theme and theme.why:
            lines += [f"_{theme.why}_", ""]
        lines += [f"Score {summary['score']} · {summary['mentions']} mentions on {len(summary['pages'])} pages", ""]
        for m in sorted(by_theme[key], key=lambda m: (m.page_no, -m.count)):
            money = f" · figures nearby: {m.money}" if m.money else ""
            link = page_url(doc, m.page_no)
            lines.append(f"- **p.{m.page_no}**" + (f" ([open]({link}))" if link else "") + f" · `{m.term}` ×{m.count}{money}  \n  {m.snippet}")
    (doc_dir(doc) / "mentions.md").write_text("\n".join(lines) + "\n")
    write_metadata(doc, org, None, themes)
    return themes


def write_org_readme(session, org: Organisation, tax: Taxonomy) -> None:
    docs = (
        session.query(Document)
        .filter(Document.ods_code == org.ods_code, Document.path.isnot(None))
        .order_by(Document.meeting_date.desc().nullslast(), Document.id)
        .all()
    )
    if not docs:
        return
    folder = settings.CORPUS_DIR / org.folder
    folder.mkdir(parents=True, exist_ok=True)
    mentions = session.query(Mention).filter_by(ods_code=org.ods_code).all()
    by_doc: dict[int, list[Mention]] = defaultdict(list)
    for m in mentions:
        by_doc[m.document_id].append(m)
    totals = theme_summary(mentions)
    signals = session.query(Signal).filter_by(ods_code=org.ods_code).order_by(Signal.score.desc()).limit(25).all()

    lines = [
        f"# {org.name}",
        "",
        f"- ODS code: {org.ods_code}",
        f"- Type: {'Mental health trust' if org.org_type == 'mh_trust' else 'Integrated care board'}",
    ]
    if org.icb_name:
        lines.append(f"- ICB: {org.icb_name}")
    if org.website:
        lines.append(f"- Website: {org.website}")
    dated = [d.meeting_date for d in docs if d.meeting_date]
    if dated:
        lines.append(f"- Papers held: {len(docs)}, meetings from {min(dated).isoformat()} to {max(dated).isoformat()}")
    lines += ["", f"_Generated {datetime.now():%Y-%m-%d %H:%M}. See `../README.md` for how to read this corpus._"]

    lines += ["", "## Themes across all papers", "", "| Theme | Score | Mentions | Most used terms |", "|---|---|---|---|"]
    for key, s in totals.items():
        label = tax.themes[key].label if key in tax.themes else key
        terms = ", ".join(list(s["terms"])[:5])
        lines.append(f"| {label} | {s['score']} | {s['mentions']} | {terms} |")

    if signals:
        lines += ["", "## Signals", ""]
        for s in signals:
            when = s.meeting_date.isoformat() if s.meeting_date else "undated"
            lines.append(f"- **{s.title}** ({when}) {s.detail}")

    lines += ["", "## Papers", "", "| Meeting | Type | Paper | Pages | Top themes |", "|---|---|---|---|---|"]
    for d in docs:
        top = list(theme_summary(by_doc.get(d.id, [])).items())[:3]
        top_txt = ", ".join(f"{tax.themes[k].label if k in tax.themes else k} ({v['score']})" for k, v in top)
        name = Path(d.path).name
        title = d.title.replace("|", "/")
        lines.append(
            f"| {d.meeting_date.isoformat() if d.meeting_date else 'undated'} | {d.kind if (d.doc_type or 'board') == 'board' else load_doctypes().label(d.doc_type)} | "
            f"[{title}]({name}/mentions.md) | {d.page_count or ''} | {top_txt} |"
        )
    (folder / "README.md").write_text("\n".join(lines) + "\n")


def build_pack(session, tax: Taxonomy, org_code: str | None, theme: str | None, since: date | None,
               max_pages: int = 150) -> Path:
    """Bundle the full text of every matching page into one folder to hand to an LLM."""
    q = session.query(Mention, Document).join(Document, Mention.document_id == Document.id)
    if org_code:
        q = q.filter(Mention.ods_code == org_code)
    if theme:
        q = q.filter(Mention.theme == theme)
    if since:
        q = q.filter(Mention.meeting_date >= since)
    page_score: dict[tuple[int, int], float] = defaultdict(float)
    page_terms: dict[tuple[int, int], set[str]] = defaultdict(set)
    docs: dict[int, Document] = {}
    for m, d in q:
        key = (d.id, m.page_no)
        page_score[key] += score(m.count, m.weight)
        page_terms[key].add(m.term)
        docs[d.id] = d
    if not page_score:
        raise ValueError("nothing matched those filters")
    chosen = sorted(page_score, key=lambda k: -page_score[k])[:max_pages]
    orgs = {o.ods_code: o for o in session.query(Organisation)}

    label = "-".join(filter(None, [org_code or "all", theme or "all-themes", since.isoformat() if since else None]))
    out = settings.PACKS_DIR / f"{datetime.now():%Y%m%d-%H%M}-{slug(label, 80)}"
    out.mkdir(parents=True, exist_ok=True)

    by_doc: dict[int, list[int]] = defaultdict(list)
    for doc_id, page_no in chosen:
        by_doc[doc_id].append(page_no)
    ordered = sorted(by_doc, key=lambda i: (docs[i].ods_code, docs[i].meeting_date or date.min))
    body = ["# Excerpts", ""]
    rows = []
    for doc_id in ordered:
        d = docs[doc_id]
        org = orgs[d.ods_code]
        when = d.meeting_date.isoformat() if d.meeting_date else "undated"
        body += [f"## {org.name} · {when} · {d.title}", "", f"Source: {d.url}", ""]
        for page_no in sorted(by_doc[doc_id]):
            page = session.query(Page).filter_by(document_id=doc_id, page_no=page_no).one()
            terms = ", ".join(sorted(page_terms[(doc_id, page_no)]))
            body += [f"### Page {page_no}" + (f" · {page.section}" if page.section else ""), "", f"_Matched: {terms}_", "", page.text, ""]
            rows.append([org.ods_code, org.name, when, d.title, page_no, round(page_score[(doc_id, page_no)], 1), terms, d.url])
    (out / "excerpts.md").write_text("\n".join(body) + "\n")
    with (out / "index.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ods_code", "organisation", "meeting_date", "paper", "page", "score", "matched_terms", "source_url"])
        w.writerows(rows)
    theme_label = tax.themes[theme].label if theme in tax.themes else "all themes"
    (out / "README.md").write_text(
        f"# Briefing pack: {theme_label}\n\n"
        f"- Organisation: {orgs[org_code].name if org_code in orgs else 'all organisations'}\n"
        f"- Meetings since: {since.isoformat() if since else 'any date'}\n"
        f"- Built: {datetime.now():%Y-%m-%d %H:%M}\n"
        f"- Contents: {len(chosen)} pages from {len(ordered)} board papers"
        + (f" (the {max_pages} highest-scoring pages; more matched)\n" if len(page_score) > max_pages else "\n")
        + "\n`excerpts.md` holds the full text of every page of NHS board papers that matched the theme's\n"
        "keywords, grouped by organisation and meeting. Page numbers refer to the published PDF at the\n"
        "source URL. `index.csv` lists the same pages with scores.\n\n"
        "## Suggested prompt\n\n"
        "> The attached excerpts are pages from NHS board papers. Using only this material, identify\n"
        "> (1) the problems these organisations describe, with scale and cost where given, (2) what they\n"
        "> say they will do and by when, (3) differences between organisations, and\n"
        f"> (4) {tax.about.get('looking_for') or 'questions they have left open'}. Cite organisation, meeting date\n"
        "> and page for every point, and say where the excerpts are too thin to support a conclusion.\n"
    )
    return out


def file_source(staged: Path, doc: Document) -> None:
    """Move a downloaded file from staging into its corpus folder."""
    folder = doc_dir(doc)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.move(str(staged), folder / f"source.{doc.file_ext}")


def restore_documents(session) -> dict:
    """Put back the database record of every document filed in the corpus, from its metadata.json.
    For when the database has been lost or damaged: the documents come back marked as fetched, so the
    next step reads and tags them again from the filed copies. Documents already recorded are left alone."""
    out = {"restored": 0, "already": 0, "unknown_organisation": 0, "unreadable": 0}
    known = {code for (code,) in session.query(Organisation.ods_code)}
    have_ids = {i for (i,) in session.query(Document.id)}
    have_urls = {(c, u) for c, u in session.query(Document.ods_code, Document.url)}
    for path in sorted(settings.CORPUS_DIR.glob("*/*/metadata.json")):
        try:
            m = json.loads(path.read_text())
            code, url = m["organisation"]["ods_code"], m["source_url"]
            source = path.parent / m["files"]["source"]
            removed = m.get("original_removed")
            if not source.exists() and not (removed and (path.parent / SAVED).exists()):
                raise FileNotFoundError(source)
        except Exception:
            out["unreadable"] += 1
            continue
        if code not in known:
            out["unknown_organisation"] += 1
            continue
        if m.get("document_id") in have_ids or (code, url) in have_urls:
            out["already"] += 1
            continue
        fetched = datetime.fromisoformat(m["fetched_at"]) if m.get("fetched_at") else None
        doc = Document(
            id=m.get("document_id"), ods_code=code, url=url, listing_url=m.get("listing_url"), title=m["title"][:400],
            kind=m.get("kind") or "other", doc_type=m.get("doc_type") or "board",
            meeting_date=date.fromisoformat(m["meeting_date"]) if m.get("meeting_date") else None, date_source=m.get("meeting_date_from"),
            status="fetched", sha256=m.get("sha256"), bytes=m.get("bytes"), file_ext=source.suffix.lstrip("."), version=m.get("version") or 1,
            path=path.parent.relative_to(settings.CORPUS_DIR).as_posix(), page_count=m.get("page_count"), ocr_pages=m.get("pages_without_text"),
            fetched_at=fetched, original_removed=datetime.fromisoformat(removed) if removed else None, **({"first_seen": fetched} if fetched else {}))
        session.add(doc)
        have_ids.add(doc.id)
        have_urls.add((code, url))
        out["restored"] += 1
    session.commit()
    return out
