"""History backups, the weekly schedule, momentum, backfill, giving up on refusing sites and disk space."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta

import httpx
import pandas as pd
import pytest
from conftest import make_pdf
from test_pipeline import PAGES, setup_org

from paperscraper import corpus, history, pipeline, schedule, settings, storage
from paperscraper.analyse import MAX_COUNT, load_taxonomy
from paperscraper.db import get_engine, session
from paperscraper.digest import changes, record_ranking
from paperscraper.export import movers
from paperscraper.http import Fetcher, FetchError, GaveUp
from paperscraper.models import Document, HostStat, Mention, Metric, NationalFile, Organisation, Page, PriorityHistory, Run, RunEvent, Signal, Source
from paperscraper.priority import priorities
from paperscraper.signals import rebuild_signals


def file_paper(s, tmp_path, name: str = "pack", when: date = date(2026, 10, 28), pages: list[str] | None = None, url: str | None = None) -> Document:
    """A paper that has been downloaded, read, tagged and filed."""
    pdf = make_pdf(tmp_path / f"{name}.pdf", pages or PAGES, toc=[[1, "Agenda", 1], [1, "Item 5 Community", 2]])
    doc = Document(ods_code="RZZ", url=url or f"https://trust.example/{name}.pdf", title=f"Board {name}", kind="pack", doc_type="board", status="fetched",
                   file_ext="pdf", meeting_date=when, date_source="link", sha256=name, bytes=pdf.stat().st_size, fetched_at=datetime(2026, 11, 1))
    s.add(doc)
    s.flush()
    pdf.rename(pipeline._staged(doc))
    pipeline.process_org(s, s.get(Organisation, "RZZ"), load_taxonomy())
    return doc


# ----------------------------------------------------------------------------------- history --
def test_history_survives_a_lost_database(workspace, tmp_path):
    raised = datetime(2026, 9, 1, 8, 30)
    with session() as s:
        _, src = setup_org(s)
        doc = file_paper(s, tmp_path)
        s.query(Signal).filter_by(document_id=doc.id).update({"created": raised})
        run = Run(command="run", started=datetime(2026, 11, 1), finished=datetime(2026, 11, 1, 1), summary={"new": 3})
        s.add_all([PriorityHistory(day=date(2026, 11, 1), ods_code="RZZ", score=80, rank=1), run, HostStat(host="trust.example", delay=9, floor=2),
                   Document(ods_code="RZZ", source_id=src.id, url="https://trust.example/old.pdf", title="Old", status="skipped", error="dated before 2026-08-16"),
                   NationalFile(id=4, dataset="oaps", url="u", path="p", sha256="x", bytes=1)])
        s.flush()
        s.add_all([Metric(dataset="oaps", ods_code="RZZ", measure="OAP02", label="Bed days", period="2026-09-30", value=12.5, file_id=4)])
        s.flush()
        s.add(RunEvent(run_id=run.id, ods_code="RZZ", stage="fetch", level="info", message="1 downloaded"))
        s.commit()
        kinds, doc_id = s.query(Signal).count(), doc.id
    path, warning = history.write_backup()
    assert warning is None and path.parent == workspace / "backups" and history.resolve(None) == path == history.resolve(path.name)

    settings.DB_PATH = workspace / "after.db"  # the workspace fixture puts this back
    with session() as s:
        s.add(Organisation(ods_code="RZZ", name="Example Mental Health NHS Foundation Trust", slug="example-mental-health", org_type="mh_trust", status="active"))
        s.add(Source(id=77, ods_code="RZZ", url="https://trust.example/board/", options={}))
        s.commit()
        assert corpus.restore_documents(s)["restored"] == 1
        out = history.restore(s, path)
        assert (out["ranking_days"], out["documents"], out["runs"], out["figures"]) == (1, 1, 1, 1)
        pipeline.process_org(s, s.get(Organisation, "RZZ"), load_taxonomy())
        assert s.query(Signal).filter(Signal.document_id == doc_id).count() == kinds
        assert {x.created for x in s.query(Signal)} == {raised}  # still old news after the rebuild
        old = s.query(Document).filter_by(status="skipped").one()
        assert old.source_id == 77 and old.first_seen  # joined to the listing by address, not by its old number
        assert s.query(PriorityHistory).one().rank == 1 and s.query(HostStat).one().delay == 9
        assert s.query(Run).one().summary == {"new": 3} and s.query(RunEvent).one().run_id == s.query(Run).one().id
        again = history.restore(s, path)  # a second time adds nothing
        assert set(again.values()) == {0}


def test_backups_are_thinned_but_never_after_a_loss(workspace):
    folder = history.backup_dir()
    folder.mkdir(parents=True)
    with session() as s:
        setup_org(s)
        s.add_all([PriorityHistory(day=date(2026, 11, d), ods_code="RZZ", score=1, rank=1) for d in (1, 8)])
    good, _ = history.write_backup()
    names = [f"history-2026{m:02d}{d:02d}-070000.zip" for m in (3, 4, 5) for d in (2, 9, 16, 23)]
    for n in names:
        (folder / n).write_bytes(good.read_bytes())
    history._prune()
    left = [p.name for p in history.backups()]
    assert len(left) == history.KEEP_NEWEST + 1 and "history-20260323-070000.zip" in left  # the last one of March

    with session() as s:
        s.query(PriorityHistory).delete()
    for n in names:
        (folder / n).write_bytes(good.read_bytes())
    time.sleep(1.1)  # names carry the second
    path, warning = history.write_backup()
    assert "papers restore" in warning and path.exists() and len(history.backups()) == len(names) + 2


# ---------------------------------------------------------------------------------- schedule --
def test_schedule_job_and_overdue_notice(workspace, monkeypatch):
    job = schedule.job(day=3, hour=6)
    assert job["ProgramArguments"][-1] == "weekly" and job["StartCalendarInterval"] == {"Weekday": 3, "Hour": 6, "Minute": 0}
    now = datetime(2026, 12, 22, 12)
    monkeypatch.setattr(schedule, "utcnow", lambda: now)
    with session() as s:
        assert schedule.days_overdue(s) is None  # nothing collected yet is not "overdue"
        s.add(Run(command="run", started=now, finished=now - timedelta(days=9), summary={"full": True}))
        s.add(Run(command="run", started=now, finished=now - timedelta(days=1), summary={"full": False}))  # one organisation
        s.commit()
        assert schedule.days_overdue(s) == 9
        s.add(Run(command="run", started=now, finished=now - timedelta(days=2), summary={"full": True}))
        s.commit()
        assert schedule.days_overdue(s) is None


def test_turning_the_schedule_on_and_off_only_touches_its_own_file(workspace, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(schedule, "plist_path", lambda: tmp_path / "agents" / "weekly.plist")
    monkeypatch.setattr(schedule, "_domain", lambda: "gui/1")

    def launchctl(*args):
        calls.append(args)
        return type("Done", (), {"returncode": 0, "stderr": ""})()

    monkeypatch.setattr(schedule, "_launchctl", launchctl)
    monkeypatch.setattr(schedule, "supported", lambda: True)
    schedule.turn_on(2, 18)
    assert schedule.status() == {"day": "Tuesday", "hour": 18, "here": True} and calls[1][0] == "bootstrap"
    schedule.turn_off()
    assert schedule.status() is None and not schedule.plist_path().exists()


def test_two_collections_do_not_overlap(workspace):
    other = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    schedule.pid_file().write_text(str(other.pid))
    with pytest.raises(RuntimeError), schedule.only_one():
        pass
    other.communicate(b"\n")
    assert not schedule.alive(other.pid)
    schedule.pid_file().write_text(str(os.getpid()))
    old = time.time() - 13 * 3600
    os.utime(schedule.pid_file(), (old, old))  # left behind by a run that ended long ago
    with schedule.only_one():
        assert schedule.pid_file().read_text() == str(os.getpid())
    assert not schedule.pid_file().exists()


# ---------------------------------------------------------------------------------- momentum --
def _meetings(s, code: str, scores: dict[int, int], docs: int = 1) -> None:
    """Mentions worth `score` at a meeting so many days ago, spread over `docs` papers."""
    for ago, points in scores.items():
        when = date.today() - timedelta(days=ago)
        for i in range(docs):
            doc = Document(ods_code=code, url=f"https://x/{code}/{ago}/{i}", title="Pack", kind="pack", status="analysed", meeting_date=when, fetched_at=datetime.now())
            s.add(doc)
            s.flush()
            s.add(Mention(document_id=doc.id, ods_code=code, meeting_date=when, page_no=1, theme="workforce", term="t", count=1, weight=points, snippet="s"))


def test_momentum_needs_history_and_compares_meetings_not_totals(workspace):
    with session() as s:
        for i in range(7):
            s.add(Organisation(ods_code=f"R{i}", name=f"Trust {i}", slug=f"t{i}", org_type="mh_trust", status="active"))
        s.flush()
        _meetings(s, "R0", {20: 50, 60: 50, 200: 10, 260: 10})  # talking about it more
        _meetings(s, "R1", {20: 10, 40: 10, 60: 10, 80: 10, 200: 10, 260: 10})  # the same, but more meetings held
        for i in range(2, 5):
            _meetings(s, f"R{i}", {20: 10, 60: 10, 200: 20, 260: 20})
        _meetings(s, "R5", {20: 90, 60: 90})  # nothing earlier to compare with
    ranked = priorities(get_engine(), load_taxonomy()).set_index("ods_code")
    assert ranked.momentum["R0"] == 100 and ranked.momentum["R1"] < 100
    assert pd.isna(ranked.momentum["R5"]) and "Rising" not in ranked.why["R5"] and "Rising" in ranked.why["R0"] and "Rising" not in ranked.why["R1"]
    assert ranked.score["R5"] == 50  # first on attention, no signals: two parts share the score
    record_ranking(get_engine(), ranked.reset_index())
    with session() as s:
        assert s.query(PriorityHistory).count() == 7

    when = pd.Timestamp(date.today())
    rows = [("A", 10, 30), ("A", 40, 30), ("A", 100, 30), ("B", 10, 99)]
    df = pd.DataFrame([{"ods_code": c, "organisation": c, "theme": "workforce", "meeting_date": when - pd.Timedelta(days=d), "score": v} for c, d, v in rows])
    out = movers(df, 90)
    assert list(out.ods_code) == ["A"] and out.change.iloc[0] == 0
    assert movers(df[df.ods_code == "B"], 90).empty


# ---------------------------------------------------------------------------------- backfill --
def test_backfill_reopens_older_papers_without_calling_them_news(workspace, tmp_path):
    old = date.today() - timedelta(days=300)
    pdf = make_pdf(tmp_path / "old.pdf", PAGES).read_bytes()
    fetcher = Fetcher(delay=0, client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=pdf))))
    with session() as s:
        org, _ = setup_org(s)
        s.add_all([Document(ods_code="RZZ", url="https://trust.example/a.pdf", title="Pack", kind="pack", meeting_date=old, date_source="link",
                            status="skipped", error="dated before 2026-08-16"),
                   Document(ods_code="RZZ", url="https://trust.example/b.pdf", title="Pack", kind="pack", meeting_date=old, status="skipped", error="dismissed: x")])
        s.commit()
        since = date.today() - timedelta(days=365)
        found = pipeline.older_papers(s, since)
        assert [d.url[-5:] for d in found] == ["a.pdf"]  # one a person dismissed stays dismissed
        found.update({"status": "discovered", "error": None}, synchronize_session=False)
        assert pipeline.fetch_org(s, fetcher, org, since=since) == 1
        pipeline.process_org(s, org, load_taxonomy())
        s.commit()
        assert s.query(Signal).filter(Signal.document_id.isnot(None)).count() and all(x.created.date() == old for x in s.query(Signal))
    c = changes(get_engine(), load_taxonomy(), 7)
    assert c["new_docs"].empty and c["new_signals"].empty


# ----------------------------------------------------------------------------- refusing sites --
def test_a_site_that_refuses_everything_is_left_alone(workspace):
    calls, waits = [], []

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        calls.append(request.url.path)
        if request.url.path.startswith("/ok"):
            return httpx.Response(200, text="x")
        raise httpx.ConnectTimeout("no answer")

    def fetcher(**kw):
        return Fetcher(delay=2, client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=waits.append, **kw)

    f = fetcher()
    with pytest.raises(FetchError):
        f.get_html("https://shut.example/a")
    with pytest.raises(GaveUp):
        f.get_html("https://shut.example/b")
    assert calls == ["/a"] * settings.GIVE_UP_AFTER

    calls.clear(), waits.clear()
    f = fetcher(memory={"shut.example": (120.0, 20.0)}, refused={"shut.example"})
    with pytest.raises(GaveUp):
        f.get_html("https://shut.example/a")
    assert calls == ["/a"] and max(waits, default=0) <= 2  # one try, without first sitting out last run's long gap

    calls.clear()
    f = fetcher(refused={"shut.example"})
    f.get_html("https://shut.example/ok")  # it has relented, so one bad file does not write it off
    with pytest.raises(FetchError):
        f.get_html("https://shut.example/bad")
    assert f.get_html("https://shut.example/ok2") and not f.stats()["shut.example"].closed


def test_documents_wait_for_the_next_run_when_a_site_stops_answering(workspace):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        raise httpx.ConnectTimeout("no answer")

    f = Fetcher(delay=1, client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda t: None, refused={"trust.example"})
    with session() as s:
        org, _ = setup_org(s)
        s.add_all([Document(ods_code="RZZ", url=f"https://trust.example/{i}.pdf", title="Pack", kind="pack", meeting_date=date(2026, 10, 28)) for i in range(3)])
        s.commit()
        assert pipeline.fetch_org(s, f, org) == 0
        assert {d.status for d in s.query(Document)} == {"discovered"}


# ------------------------------------------------------------------------------------ tagging --
def test_quick_check_never_loses_a_match():
    """Every term must still be found in text written the ways its pattern allows."""
    tax = load_taxonomy()
    quick = [t for t in tax.terms if t.needs]
    assert len(quick) > 0.8 * len(tax.terms)
    for t in quick:
        for text in (t.label, t.label.replace(" ", "-"), t.label.replace(" ", " \n"), t.label + "s", t.label.upper()):
            if t.regex.search(text):
                assert t.needs in text.lower(), t
    page = "Safe-Staffing and UNDERLYING DEFICIT figures. " * (MAX_COUNT + 2)
    assert {h.term for h in tax.match_page(page)} >= {"safe staffing", "underlying deficit"}


# --------------------------------------------------------------------------------- disk space --
DULL = ["Minutes of the last meeting were agreed by the board without any amendment being made.",
        "Any other business. There was none, and the chair closed the meeting at four o'clock."]


def _has_pdf(doc: Document) -> bool:
    return (corpus.doc_dir(doc) / "source.pdf").exists()


def _pages(s, doc_id: int) -> list:
    return [(p.page_no, p.section, p.text) for p in s.query(Page).filter_by(document_id=doc_id).order_by(Page.page_no)]


def test_old_originals_go_but_their_text_stays_usable(workspace, tmp_path):
    today = date(2026, 12, 22)
    with session() as s:
        setup_org(s)
        plain = file_paper(s, tmp_path, "plain", date(2025, 3, 5), DULL)
        flagged = file_paper(s, tmp_path, "flagged", date(2025, 3, 6))
        recent = file_paper(s, tmp_path, "recent", date(2026, 11, 5), DULL + ["x" * 60])
        by_hand = file_paper(s, tmp_path, "byhand", date(2025, 3, 7), DULL + ["y" * 60], url="manual://RZZ/byhand.pdf")
        s.commit()
        assert s.query(Signal).filter_by(document_id=flagged.id).count()
        assert storage.keep_months() is None and storage.removable_originals(s, None, today) == []  # kept unless asked
        assert [d.id for d, *_ in storage.removable_originals(s, 12, today)] == [plain.id]
        before = _pages(s, plain.id)
        assert storage.remove_originals(s, 12, today)[0] == 1
        assert not _has_pdf(plain) and json.loads((corpus.doc_dir(plain) / "metadata.json").read_text())["original_removed"]
        assert all(_has_pdf(d) for d in (flagged, recent, by_hand))
        assert storage.remove_originals(s, 0, today)[0] == 2  # text only: everything with a link to go back to
        assert _has_pdf(by_hand) and not _has_pdf(flagged) and not _has_pdf(recent)
        plain_id = plain.id

    settings.DB_PATH = workspace / "after.db"  # and the papers still come back if the database is lost
    with session() as s:
        setup_org(s)
        out = corpus.restore_documents(s)
        assert out["restored"] == 4 and out["unreadable"] == 0
        pipeline.process_org(s, s.get(Organisation, "RZZ"), load_taxonomy())
        doc = s.get(Document, plain_id)
        assert doc.status == "analysed" and doc.original_removed and _pages(s, plain_id) == before


def test_an_original_stays_unless_its_text_checks_out(workspace, tmp_path):
    with session() as s:
        setup_org(s)
        blank = file_paper(s, tmp_path, "blank", pages=DULL + ["", ""])  # half the pages gave no text
        differs = file_paper(s, tmp_path, "differs", pages=DULL + ["z" * 60])
        picture = file_paper(s, tmp_path, "picture", pages=DULL + ["p" * 60])
        old_style = file_paper(s, tmp_path, "oldstyle", pages=DULL + ["o" * 60])
        s.query(Page).filter_by(document_id=differs.id, page_no=1).update({"text": "something else"})
        saved = corpus.saved_text(corpus.doc_dir(picture))
        saved.unread_images = 1
        corpus.save_text(corpus.doc_dir(picture), saved)
        (corpus.doc_dir(old_style) / corpus.SAVED).unlink()
        s.commit()
        assert storage.removable_originals(s, 0) == []
        assert all(_has_pdf(d) for d in (blank, differs, picture, old_style))


def test_choice_to_keep_text_only_is_remembered(workspace, monkeypatch):
    storage.set_keep_months(0)
    assert storage.keep_months() == 0
    monkeypatch.setattr(settings, "KEEP_ORIGINALS_MONTHS", 12)  # the setting wins over the dashboard
    assert storage.keep_months() == 12
    monkeypatch.setattr(settings, "KEEP_ORIGINALS_MONTHS", None)
    storage.set_keep_months(None)
    assert storage.keep_months() is None


# --------------------------------------------------------------------------- formatted Markdown --
def _formatted_pdf(path):
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), "Finance report", fontsize=20)
    page.insert_textbox(pymupdf.Rect(50, 80, 545, 160), "The Trust reported a deficit for the month, driven by the cost of beds bought from "
                        "other providers. The board is asked to note the position.\n\u00b7 Agency spend fell\n\u00b7 Bed days rose", fontsize=10)
    for r, row in enumerate([("Measure", "Plan", "Actual"), ("Bed days", "120", "310"), ("Agency", "4.1", "3.8")]):
        for c, value in enumerate(row):
            box = pymupdf.Rect(50 + c * 120, 200 + r * 24, 170 + c * 120, 224 + r * 24)
            page.draw_rect(box)
            page.insert_text((box.x0 + 5, box.y0 + 16), value, fontsize=10)
    doc.save(path)
    doc.close()


def test_pages_become_markdown_with_links_back_to_the_paper(workspace, tmp_path):
    from paperscraper.extract import extract

    pdf = tmp_path / "f.pdf"
    _formatted_pdf(pdf)
    ex = extract(pdf, "pdf")
    md = ex.markdown[0]
    assert "### Finance report" in md and "| Measure | Plan | Actual |\n| --- | --- | --- |\n| Bed days | 120 | 310 |" in md
    assert "- Agency spend fell" in md and "###" not in ex.pages[0] and "|" not in ex.pages[0]  # scoring still sees plain text

    with session() as s:
        setup_org(s)
        doc = file_paper(s, tmp_path, "a (final)", url="https://trust.example/a (final).pdf")
        folder = corpus.doc_dir(doc)
        link = "(https://trust.example/a%20%28final%29.pdf#page=2)"
        assert link in (folder / "document.md").read_text() and link in (folder / "mentions.md").read_text()
        doc.url = "manual://RZZ/a.pdf"
        assert corpus.page_url(doc, 2) is None


def test_formatting_never_loses_text(monkeypatch, tmp_path):
    import pymupdf

    from paperscraper import formatted

    pdf = make_pdf(tmp_path / "p.pdf", PAGES)
    with pymupdf.open(pdf) as doc:
        plain = doc[1].get_text("text")
        assert formatted.lost(plain, formatted.page_markdown(doc[1], plain, 10)) == 0
        monkeypatch.setattr(formatted, "_line", lambda line, body: ("gone", 0, False))
        assert formatted.page_markdown(doc[1], plain, 10) == plain  # the plain text is used instead


def test_text_in_pictures_is_read_or_recorded_as_unread(monkeypatch, tmp_path):
    import pymupdf

    from paperscraper import ocr
    from paperscraper.extract import extract

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 120), "The chart below shows demand for community mental health teams this year.", fontsize=10)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40))
    pix.clear_with(200)
    page.insert_image(pymupdf.Rect(50, 200, 500, 600), pixmap=pix)
    doc.save(tmp_path / "chart.pdf")
    seen = "Referrals waiting longer than eighteen weeks\nThe chart below shows demand"
    monkeypatch.setattr(ocr, "available", lambda: True)
    monkeypatch.setattr(ocr, "read_page", lambda page, fast=None, area=None: seen)
    ex = extract(tmp_path / "chart.pdf", "pdf")
    assert "eighteen weeks" in ex.pages[0] and "> **Text in an image:**" in ex.markdown[0] and ex.unread_images == 0
    assert ex.pages[0].count("shows demand") == 1  # not repeated when the page already says it
    monkeypatch.setattr(ocr, "available", lambda: False)
    assert extract(tmp_path / "chart.pdf", "pdf").unread_images == 1


def test_papers_filed_before_are_converted_in_place(workspace, tmp_path):
    with session() as s:
        org, _ = setup_org(s)
        doc = file_paper(s, tmp_path)
        broken = file_paper(s, tmp_path, "broken", date(2026, 11, 4), DULL)
        for d in (doc, broken):
            (corpus.doc_dir(d) / corpus.SAVED).unlink()
            (corpus.doc_dir(d) / "document.md").write_text("old style")
        (corpus.doc_dir(broken) / "source.pdf").write_bytes(b"not a pdf")
        s.commit()
        mentions, kept = s.query(Mention).filter_by(document_id=doc.id).count(), _pages(s, broken.id)
        assert {d.id for d in pipeline.unconverted(s)} == {doc.id, broken.id}
        out = pipeline.convert_org(s, org, load_taxonomy())
        assert out == {"analysed": 1, "failed": 1}
        assert "[Page 1 of the original]" in (corpus.doc_dir(doc) / "document.md").read_text()
        assert s.query(Mention).filter_by(document_id=doc.id).count() == mentions
        s.expire_all()
        assert s.get(Document, broken.id).status == "analysed" and _pages(s, broken.id) == kept  # untouched
        assert (corpus.doc_dir(broken) / "document.md").read_text() == "old style"


def test_only_real_leftovers_are_cleared(workspace, tmp_path):
    with session() as s:
        setup_org(s)
        waiting = Document(ods_code="RZZ", url="https://t/1.pdf", title="a", status="fetched", file_ext="pdf")
        failed = Document(ods_code="RZZ", url="https://t/2.pdf", title="b", status="failed", file_ext="docx")
        saved = Document(ods_code="RZZ", url="manual://RZZ/3.docx", title="c", status="failed", file_ext="docx")
        s.add_all([waiting, failed, saved])
        s.commit()
        files = {d.id: pipeline._staged(d) for d in (waiting, failed, saved)}
        fresh = pipeline.staging_dir() / "999.part"
        old = time.time() - 2 * storage.SETTLED
        for f in files.values():
            f.write_text("x")
            os.utime(f, (old, old))
        fresh.write_text("still downloading")
        aside = workspace / "set-aside" / "RZZ-example" / "paper"
        aside.mkdir(parents=True)
        (aside / "source.pdf").write_text("xx")
        assert storage.clear_leftovers(s) == 3
        assert files[waiting.id].exists() and files[saved.id].exists() and fresh.exists() and not files[failed.id].exists()
        assert not (workspace / "set-aside").exists()


def test_signal_dates_for_figures_are_left_alone(workspace):
    """National figures are published months late as a rule, so their signals are news when they arrive."""
    from paperscraper.analyse import Taxonomy

    tax = Taxonomy({"themes": {"a": {"terms": ["b"]}}, "signals": {"low": {"rule": "metric", "measure": "M", "below": 50, "title": "low"}}})
    with session() as s:
        setup_org(s)
        s.add(Metric(dataset="d", ods_code="RZZ", measure="M", label="M", period=(date.today() - timedelta(days=200)).isoformat(), value=1))
        s.commit()
        rebuild_signals(s, "RZZ", tax)
        s.commit()
        assert (datetime.now() - s.query(Signal).one().created).days <= 1
