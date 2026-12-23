"""Keep the data folder from growing for ever: leftovers that can go, and old original files whose text is kept."""

from __future__ import annotations

import shutil
import time
from datetime import date
from pathlib import Path

from sqlalchemy import func

from . import corpus, settings
from .doctypes import BOARD
from .models import Document, Organisation, Page, Signal, utcnow

SETTLED = 24 * 3600  # seconds a file must have been left alone before it counts as a leftover
UNREAD_SHARE = 0.1  # with more unread pages than this, the original is the only full record
POLICY = "keep-originals-months"  # the choice made on the dashboard, in the data folder


def folder_bytes(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.is_dir() else 0


def usage(session) -> dict[str, int]:
    """Bytes used, by what they are for."""
    originals = sum(f.stat().st_size for f in settings.CORPUS_DIR.glob("*/*/source.*"))
    return {
        "Original papers": originals,
        "Text and excerpts": folder_bytes(settings.CORPUS_DIR) - originals,
        "Database": sum(f.stat().st_size for f in settings.DB_PATH.parent.glob(f"{settings.DB_PATH.name}*")),
        "National figures": folder_bytes(settings.NATIONAL_DIR),
        "Leftovers that can be cleared": sum(size for _, size, _ in leftovers(session)),
    }


def leftovers(session) -> list[tuple[Path, int, str]]:
    """(path, bytes, why) for everything that nothing uses any more."""
    out = []
    aside = settings.DATA_DIR / "set-aside"
    if folder_bytes(aside):
        out.append((aside, folder_bytes(aside), "papers replaced by a better edition, or not a kind of document collected"))
    waiting = {i for (i,) in session.query(Document.id).filter_by(status="fetched")}
    by_hand = {i for (i,) in session.query(Document.id).filter(Document.url.like("manual://%"))}
    staging = settings.DATA_DIR / "staging"
    for f in sorted(staging.iterdir()) if staging.is_dir() else []:
        number = int(f.stem) if f.stem.isdigit() else None
        if f.is_file() and number not in waiting and number not in by_hand and time.time() - f.stat().st_mtime > SETTLED:
            out.append((f, f.stat().st_size, "a download that was interrupted or could not be read"))
    return out


def clear_leftovers(session) -> int:
    """Delete the leftovers. Returns the bytes freed."""
    freed = 0
    for path, size, _ in leftovers(session):
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
        freed += size
    return freed


def keep_months() -> int | None:
    """How long originals are kept: None for ever, 0 only until read, otherwise months after the meeting."""
    if settings.KEEP_ORIGINALS_MONTHS is not None:
        return settings.KEEP_ORIGINALS_MONTHS
    try:
        return int((settings.DATA_DIR / POLICY).read_text())
    except (OSError, ValueError):
        return None


def set_keep_months(months: int | None) -> None:
    f = settings.DATA_DIR / POLICY
    if months is None:
        f.unlink(missing_ok=True)
    else:
        f.write_text(str(months))


def checked(session, doc: Document) -> bool:
    """Whether everything readable in the original is safely in the saved text: the copy on disk matches the
    database page for page, hardly any page came out blank, and no picture was left unread."""
    folder = corpus.doc_dir(doc)
    saved = corpus.saved_text(folder)
    if not saved or saved.unread_images or not (folder / "document.md").is_file():
        return False
    if not doc.page_count or saved.ocr_pages > UNREAD_SHARE * doc.page_count:
        return False
    return saved.pages == [t for (t,) in session.query(Page.text).filter_by(document_id=doc.id).order_by(Page.page_no)]


def removable_originals(session, months: int | None, today: date | None = None) -> list[tuple[Document, Path, int]]:
    """PDFs that can go. With `months` at 0, every one that has been read and checked. Otherwise board papers
    from meetings longer ago than that, except those behind a signal. Never papers saved by hand, which have
    no link to go back to, and never one that fails the check."""
    if months is None:
        return []
    docs = session.query(Document).filter(
        Document.status == "analysed", Document.path.isnot(None), Document.file_ext == "pdf", Document.original_removed.is_(None),
        Document.url.like("http%"))
    if months > 0:
        behind_signal = session.query(Signal.document_id).filter(Signal.document_id.isnot(None))
        docs = docs.filter(func.coalesce(Document.doc_type, BOARD) == BOARD, Document.id.notin_(behind_signal),
                           Document.meeting_date < settings.months_ago(today or date.today(), months))
    out = []
    for doc in docs.order_by(Document.meeting_date):
        source = corpus.doc_dir(doc) / "source.pdf"
        if source.is_file() and checked(session, doc):
            out.append((doc, source, source.stat().st_size))
    return out


def remove_originals(session, months: int | None, today: date | None = None) -> tuple[int, int]:
    """Delete those files, keeping the text, excerpts and database entries. Returns (files, bytes freed)."""
    n = freed = 0
    for doc, source, size in removable_originals(session, months, today):
        doc.original_removed = utcnow()
        corpus.write_metadata(doc, session.get(Organisation, doc.ods_code), None, corpus.saved_themes(doc))
        session.commit()  # recorded first: a file with no record of why it is missing would look like damage
        source.unlink()
        n, freed = n + 1, freed + size
    return n, freed
