"""Turn a downloaded PDF or Word file into page-level text."""

from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

OCR_MIN_CHARS = 40  # a page with less text than this probably has no text layer


@dataclass
class Extracted:
    pages: list[str]
    sections: dict[int, str] = field(default_factory=dict)  # page number -> heading that starts there
    ocr_pages: int = 0  # pages with no usable text, after text recognition has been tried
    markdown: list[str] | None = None  # the same pages with headings, lists and tables, where the format allows it
    unread_images: int = 0  # pages with a large image whose text could not be read on this machine

    def section_for(self, page_no: int) -> str | None:
        starts = [p for p in self.sections if p <= page_no]
        return self.sections[max(starts)] if starts else None


def _tidy(text: str) -> str:
    text = text.replace("\x00", "").replace("­", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_pdf(path: Path) -> Extracted:
    import pymupdf as fitz

    from . import formatted, ocr

    fitz.TOOLS.mupdf_display_errors(False)  # faults it works around itself, which would fill the run log
    use_ocr = ocr.available()
    with fitz.open(path) as doc:
        pages, markdown, unread_images = [], [], 0
        body = formatted.body_size(doc)
        for page in doc:
            text = _tidy(page.get_text("text"))
            if len(text) < OCR_MIN_CHARS and use_ocr:  # a scanned page: read it from its image
                try:
                    text = _tidy(ocr.read_page(page)) or text
                except Exception:  # noqa: S110 - an unreadable image leaves the page as it was
                    pass
                pages.append(text)
                markdown.append(text)
                continue
            shown, images = formatted.page_markdown(page, text, body), formatted.big_images(page)
            if images and use_ocr:  # charts and tables that were pasted in as pictures
                try:
                    seen = formatted.new_lines(text, _tidy(ocr.read_page(page, area=fitz.Rect(formatted.around(images)))))
                except Exception:
                    seen, unread_images = [], unread_images + 1
                if seen:
                    text += "\n\n[Text in an image]\n" + "\n".join(seen)
                    shown += "\n\n> **Text in an image:**\n> " + "  \n> ".join(seen)
            elif images:
                unread_images += 1
            pages.append(text)
            markdown.append(shown)
        sections: dict[int, str] = {}
        try:
            for level, title, page_no in doc.get_toc():
                title = re.sub(r"\s+", " ", title).strip()
                if level <= 2 and title and 1 <= page_no <= len(pages):
                    sections.setdefault(page_no, title[:300])
        except Exception:  # damaged outline: carry on without headings
            sections = {}
    ocr = sum(1 for p in pages if len(p) < OCR_MIN_CHARS)
    return Extracted(pages, sections, ocr, markdown, unread_images)


def extract_docx(path: Path, page_chars: int = 3500) -> Extracted:
    """Word files have no fixed pages, so text is cut into page-sized blocks at paragraph breaks."""
    import docx

    d = docx.Document(str(path))
    paras = [p.text.strip() for p in d.paragraphs if p.text.strip()]
    for table in d.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                paras.append(" | ".join(dict.fromkeys(cells)))
    pages, cur, size = [], [], 0
    for p in paras:
        if size + len(p) > page_chars and cur:
            pages.append("\n\n".join(cur))
            cur, size = [], 0
        cur.append(p)
        size += len(p)
    if cur:
        pages.append("\n\n".join(cur))
    return Extracted(pages or [""])


def extract_zip(path: Path, max_member_bytes: int = 300 * 1024 * 1024) -> Extracted:
    """A zip of papers (some trusts publish one per meeting): read each PDF or Word file in name order.

    Members are read into temporary files with fixed names; nothing is unpacked to the paths in the archive.
    """
    out = Extracted(pages=[], markdown=[])
    with zipfile.ZipFile(path) as zf, tempfile.TemporaryDirectory() as tmp:
        members = sorted((m for m in zf.infolist() if not m.is_dir()), key=lambda m: m.filename.lower())
        for m in members:
            name = m.filename.rsplit("/", 1)[-1]
            ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if ext not in ("pdf", "docx") or name.startswith(("~", ".")) or m.file_size > max_member_bytes:
                continue
            target = Path(tmp) / f"member.{ext}"
            with zf.open(m) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            try:
                part = extract_pdf(target) if ext == "pdf" else extract_docx(target)
            except Exception:  # noqa: S112 - one unreadable member should not lose the rest of the pack
                continue
            offset = len(out.pages)
            out.sections[offset + 1] = name.rsplit(".", 1)[0]
            for page_no, heading in part.sections.items():
                if page_no > 1:
                    out.sections[offset + page_no] = heading
            out.pages.extend(part.pages)
            out.markdown.extend(part.markdown or part.pages)
            out.unread_images += part.unread_images
            out.ocr_pages += part.ocr_pages
    if not out.pages:
        raise ValueError("zip contains no readable PDF or Word files")
    return out


def _xml_text(data: bytes, para: str, run: str) -> list[str]:
    """Text of each `para` element, joining its `run` elements (local names, any namespace)."""
    from lxml import etree

    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))
    lines = ("".join(t.text or "" for t in p.iterfind(f".//{{*}}{run}")).strip() for p in root.iterfind(f".//{{*}}{para}"))
    return [x for x in lines if x]


def _numbered(names: list[str], pattern: str) -> list[str]:
    found = [(int(m.group(1)), n) for n in names if (m := re.fullmatch(pattern, n))]
    return [n for _, n in sorted(found)]


def extract_pptx(path: Path) -> Extracted:
    """PowerPoint: one page per slide."""
    with zipfile.ZipFile(path) as zf:
        slides = _numbered(zf.namelist(), r"ppt/slides/slide(\d+)\.xml")
        return Extracted(["\n".join(_xml_text(zf.read(n), "p", "t")) for n in slides] or [""])


def extract_xlsx(path: Path, page_chars: int = 3500) -> Extracted:
    """Excel: the text cells of each sheet, cut into page-sized blocks. Bare numbers are left out,
    because without their column headings beside them they mean nothing on a page of text."""
    from lxml import etree

    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    pages: list[str] = []
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = etree.fromstring(zf.read("xl/sharedStrings.xml"), parser)
            shared = ["".join(t.text or "" for t in si.iterfind(".//{*}t")).strip() for si in root.iterfind("{*}si")]
        for name in _numbered(names, r"xl/worksheets/sheet(\d+)\.xml"):
            cur, size = [], 0
            for row in etree.fromstring(zf.read(name), parser).iterfind(".//{*}row"):
                cells = []
                for c in row.iterfind("{*}c"):
                    v = c.find("{*}v")
                    if c.get("t") == "s" and v is not None and v.text and int(v.text) < len(shared):
                        cells.append(shared[int(v.text)])
                    elif c.get("t") == "inlineStr":
                        cells.append("".join(t.text or "" for t in c.iterfind(".//{*}t")).strip())
                line = " | ".join(x for x in cells if x)
                if not line:
                    continue
                if size + len(line) > page_chars and cur:
                    pages.append("\n".join(cur))
                    cur, size = [], 0
                cur.append(line)
                size += len(line)
            if cur:
                pages.append("\n".join(cur))
    return Extracted(pages or [""])


def _office_kind(path: Path) -> str | None:
    """Which Office format a zip-based file really is: sites often serve these with no extension."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
    except zipfile.BadZipFile:
        return None
    for member, kind in (("word/document.xml", "docx"), ("ppt/presentation.xml", "pptx"), ("xl/workbook.xml", "xlsx")):
        if member in names:
            return kind
    return None


def extract(path: Path, ext: str) -> Extracted:
    if ext == "pdf":
        return extract_pdf(path)
    if ext in ("zip", "docx") and zipfile.is_zipfile(path):
        kind = _office_kind(path)
        if kind == "pptx":
            return extract_pptx(path)
        if kind == "xlsx":
            return extract_xlsx(path)
        if kind is None:
            return extract_zip(path)
        return extract_docx(path)
    if ext == "docx":
        return extract_docx(path)
    raise ValueError(f"unsupported file type: {ext}")
