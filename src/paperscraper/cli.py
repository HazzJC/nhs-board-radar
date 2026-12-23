"""Command line: `papers --help`."""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import typer
from sqlalchemy import func

from . import corpus, history, pipeline, registry, settings, storage
from . import schedule as weekly_job
from .analyse import load_taxonomy
from .db import get_engine, session
from .discover import run_discovery
from .doctypes import BOARD, load_doctypes
from .export import write_crm_csv
from .http import Fetcher
from .models import Document, HostStat, Mention, Organisation, Run, RunEvent, Signal, Source, utcnow

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Collect and analyse NHS board papers and other published documents.")
registry_app = typer.Typer(no_args_is_help=True, help="Organisation list and board-paper listing pages.")
app.add_typer(registry_app, name="registry")


_PRINT = threading.Lock()


class RunLog:
    """Writes progress to the terminal and to the run_events table. Safe to share between worker threads:
    each worker passes its own database session to `for_org`."""

    def __init__(self, s, command: str):
        self.s = s
        self.run = Run(command=command)
        s.add(self.run)
        s.commit()
        self.run_id = self.run.id
        self.counts: dict[str, int] = {}

    def for_org(self, org: Organisation, stage: str, s=None):
        s = s or self.s
        code, name, run_id = org.ods_code, org.name[:45], self.run_id

        def log(level: str, message: str):
            s.add(RunEvent(run_id=run_id, ods_code=code, stage=stage, level=level, message=message))
            colour = {"warn": typer.colors.YELLOW, "error": typer.colors.RED}.get(level)
            with _PRINT:
                typer.secho(f"  [{stage}] {code} {name}: {message}", fg=colour)
        return log

    def add(self, key: str, n: int = 1):
        with _PRINT:
            self.counts[key] = self.counts.get(key, 0) + n

    def finish(self):
        self.run.finished, self.run.summary = utcnow(), self.counts
        self.s.commit()


def make_fetcher(delay: float | None = None) -> Fetcher:
    """A fetcher that starts each site at the pace it tolerated last time."""
    with session() as s:
        memory, refused = {}, set()
        for h in s.query(HostStat):
            if h.last_run_requests and h.last_run_rejections >= h.last_run_requests:
                refused.add(h.host)
            if h.blocked and not h.throttled:  # only ever refused, never told to slow down: see Fetcher._pushed_back
                memory[h.host] = (min(h.delay, settings.DEFAULT_DELAY * 4), min(h.floor, settings.DEFAULT_DELAY))
            else:
                memory[h.host] = (h.delay, h.floor)
    return Fetcher(delay=delay, memory=memory, refused=refused)


def save_pacing(fetcher: Fetcher, echo: bool = True) -> dict:
    """Store what each site tolerated this run and return the totals."""
    paces = fetcher.stats()
    with session() as s:
        for host, p in paces.items():
            row = s.get(HostStat, host) or HostStat(host=host, requests=0, throttled=0, dropped=0, blocked=0)
            row.delay, row.floor, row.crawl_delay = p.delay, p.floor, p.crawl_delay
            row.requests += p.requests
            row.throttled += p.throttled
            row.dropped += p.dropped
            row.blocked += p.blocked
            row.last_run_requests, row.last_run_rejections, row.updated = p.requests, p.rejections, utcnow()
            s.add(row)
    total = sum(p.requests for p in paces.values())
    out = {
        "sites": len(paces), "requests": total, "throttled": sum(p.throttled for p in paces.values()),
        "dropped": sum(p.dropped for p in paces.values()), "blocked": sum(p.blocked for p in paces.values()),
        "at_fastest": sum(1 for p in paces.values() if p.delay <= p.floor + 1e-9),
    }
    if echo and paces:
        rejected = out["throttled"] + out["dropped"] + out["blocked"]
        typer.echo(f"Pacing: {total} requests to {len(paces)} sites; {rejected} pushed back ({rejected / max(total, 1):.1%}: "
                   f"{out['throttled']} throttled, {out['dropped']} dropped, {out['blocked']} refused); "
                   f"{out['at_fastest']} sites at their fastest allowed pace")
        for host, p in sorted(paces.items(), key=lambda kv: -kv[1].rejections)[:8]:
            if p.rejections:
                typer.secho(f"  {host}: {p.rejections} of {p.requests} pushed back; now {p.delay:.0f}s apart", fg=typer.colors.YELLOW)
    return out


def save_history(ranking: bool = False) -> None:
    """Record today's ranking if asked, then back up what the papers alone cannot bring back. Never stops a run."""
    try:
        if ranking:
            from .digest import record_ranking
            from .priority import priorities

            record_ranking(get_engine(), priorities(get_engine(), load_taxonomy()))
        path, warning = history.write_backup()
        typer.echo(f"History backed up to {path}")
        if warning:
            typer.secho(f"  Check this: {warning}", fg=typer.colors.YELLOW)
    except Exception as e:
        typer.secho(f"  History was not backed up: {e}", fg=typer.colors.RED)


def tidy_originals() -> None:
    """Remove PDFs whose text is saved, if the user has chosen not to keep them."""
    months = storage.keep_months()
    if months is None:
        return
    with session() as s:
        n, freed = storage.remove_originals(s, months)
    if n:
        typer.echo(f"{n} PDFs removed now that their text is saved, {freed / 1e6:,.0f} MB freed")


def _process_job(code: str, run_id: int, reanalyse: bool = False, convert: bool = False) -> dict:
    """Read and tag one organisation's waiting documents. Runs in a worker process."""
    with session() as s:
        o = s.get(Organisation, code)
        stage, name = "analyse", o.name[:45]

        def log(level: str, message: str):
            s.add(RunEvent(run_id=run_id, ods_code=code, stage=stage, level=level, message=message))
            typer.secho(f"  [{stage}] {code} {name}: {message}", fg={"warn": typer.colors.YELLOW, "error": typer.colors.RED}.get(level))

        if convert:
            return pipeline.convert_org(s, o, load_taxonomy(), log)
        return pipeline.process_org(s, o, load_taxonomy(), log, reanalyse=reanalyse)


def _process_all(codes: list[str], log: RunLog, workers: int, reanalyse: bool = False, convert: bool = False) -> None:
    """Read and tag several organisations at once. One failing does not stop the rest."""
    def note(code: str, get) -> None:
        try:
            log.add("analysed", get()["analysed"])
        except Exception as e:
            log.add("errors")
            typer.secho(f"  {code} failed: {type(e).__name__}: {e}", fg=typer.colors.RED)

    if workers < 1 or len(codes) < 2:
        for code in codes:
            note(code, lambda code=code: _process_job(code, log.run_id, reanalyse, convert))
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(_process_job, code, log.run_id, reanalyse, convert): code for code in codes}
        for job in as_completed(jobs):
            note(jobs[job], job.result)


def _orgs(s, org: list[str] | None, org_type: str | None = None) -> list[Organisation]:
    q = s.query(Organisation).filter_by(status="active")
    if org:
        q = q.filter(Organisation.ods_code.in_([o.upper() for o in org]))
    if org_type:
        q = q.filter_by(org_type=org_type)
    found = q.order_by(Organisation.org_type.desc(), Organisation.name).all()
    if org and len(found) != len(set(org)):
        missing = {o.upper() for o in org} - {o.ods_code for o in found}
        raise typer.BadParameter(f"unknown or closed ODS code(s): {', '.join(sorted(missing))}")
    return found


@registry_app.command("build")
def registry_build(seed_dir: Path = typer.Argument(..., help="Folder holding mental_health_trusts.json and icb_config.json")):
    """Rebuild config/organisations.csv and config/sources.yaml from the NHS directory and a seed list."""
    out = registry.build_registry(seed_dir)
    typer.echo(f"{out['trusts']} mental health trusts, {out['icbs_active']} active ICBs, {out['icbs_closed']} closed ICBs")
    for name in out["unmatched"]:
        typer.secho(f"  no ODS match for seed entry: {name}", fg=typer.colors.YELLOW)
    for name in out["no_listing"]:
        typer.secho(f"  no listing URL yet: {name}", fg=typer.colors.YELLOW)


@registry_app.command("sync")
def registry_sync():
    """Load the config files into the database."""
    settings.ensure_dirs()
    with session() as s:
        out = registry.sync_registry(s)
    typer.echo(f"{out['organisations']} organisations, {out['sources']} listing pages")


@registry_app.command("find")
def registry_find(
    org: list[str] | None = typer.Option(None, "--org", "-o", help="ODS code; default: every organisation that needs one"),
    publications: bool = typer.Option(False, help="Look for annual reports, quality accounts and strategies instead of board papers"),
    write: bool = typer.Option(True, help="Save what is found to config/sources.yaml (marked unverified)"),
    workers: int = typer.Option(settings.WORKERS, help="Organisations to work on at once"),
):
    """Look for an organisation's listing pages, starting from its home page."""
    from .finder import find_listing, find_publications

    fetcher = make_fetcher()
    with session() as s:
        registry.sync_registry(s)
        s.commit()
        orgs = _orgs(s, org)
        if not org and publications:
            orgs = [o for o in orgs if not any(x.enabled and (x.options or {}).get("type") for x in o.sources)]
        elif not org:
            orgs = [o for o in orgs if not any(x.enabled and x.status in ("ok", "new", "blocked") for x in o.sources)]
        todo = [(o.ods_code, o.name, o.website) for o in orgs]

    def work(code: str, name: str, website: str | None) -> bool:
        if not website:
            typer.secho(f"{name}: no website on record", fg=typer.colors.YELLOW)
            return False
        hits = (find_publications if publications else find_listing)(fetcher, website)
        if not hits:
            typer.secho(f"{name}: nothing found", fg=typer.colors.YELLOW)
            return False
        typer.echo(f"{name}: {hits[0][0]} ({hits[0][1]} documents)")
        if write:
            registry.add_listings(code, name, [u for u, _ in hits[: 3 if publications else 2]],
                                  "Listing found automatically; check it and set verified: true.",
                                  doc_type="publications" if publications else None, replace=True)
        return True

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        found = sum(pool.map(lambda t: work(*t), todo))
    save_pacing(fetcher)
    if write:
        with session() as s:
            registry.sync_registry(s)
    typer.echo(f"Found a listing for {found} of {len(todo)} organisations")


@registry_app.command("verify")
def registry_verify(
    org: list[str] | None = typer.Option(None, "--org", "-o", help="ODS code; default: every active organisation"),
    dry_run: bool = typer.Option(False, help="Report only; do not change config/sources.yaml"),
    workers: int = typer.Option(settings.WORKERS, help="Listings to read at once"),
):
    """Read every listing page and check it still returns current documents. Publications pages saved
    as board-paper listings are retyped, and dead or redundant listings are removed where a working
    one remains."""
    from . import verify

    fetcher = make_fetcher()
    results = verify.audit_listings(fetcher, org, workers)
    save_pacing(fetcher)
    tally: dict[str, int] = {}
    for code, checks in sorted(results.items()):
        for c in checks:
            tally[c.verdict] = tally.get(c.verdict, 0) + 1
            if c.verdict not in ("ok", "disabled"):
                typer.secho(f"  {code} {c.verdict}: {c.url} ({c.detail})", fg=typer.colors.YELLOW)
    no_board = [code for code, checks in results.items() if not any(c.verdict == "ok" and c.type == BOARD for c in checks)]
    typer.echo("Listings: " + ", ".join(f"{n} {k}" for k, n in sorted(tally.items())))
    typer.echo(f"{len(results) - len(no_board)} of {len(results)} organisations have a working board-paper listing"
               + (f"; without one: {', '.join(sorted(no_board))}" if no_board else ""))
    if dry_run:
        return
    changes = verify.apply_audit(results)
    with session() as s:
        registry.sync_registry(s)
    typer.echo(f"{len(changes)} change(s) written to config/sources.yaml")


@registry_app.command("add")
def registry_add(
    code: str = typer.Argument(..., help="ODS code, e.g. RV5"),
    org_type: str = typer.Option("mh_trust", "--type", help="mh_trust, icb, acute_trust, community_trust or any label of your own"),
    website: str | None = typer.Option(None, help="Home page; default: the one in the NHS directory"),
    listing: list[str] | None = typer.Option(None, help="Board-paper listing page; repeat for several. Default: look for it."),
    name: str | None = typer.Option(None, help="Name to show; default: the NHS directory name"),
):
    """Add an organisation of any type by its ODS code."""
    from .finder import find_listing

    try:
        row = registry.lookup_org(code)
    except Exception as e:
        raise typer.BadParameter(f"{code.upper()} could not be found in the NHS directory ({e})")
    row |= {"org_type": org_type, "icb_name": "", "name": name or row["name"], "website": website or row["website"]}
    urls = list(listing or [])
    if not urls and row["website"]:
        typer.echo(f"Looking for the board papers page on {row['website']} ...")
        urls = [u for u, _ in find_listing(Fetcher(), row["website"])[:2]]
    note = "" if listing else "Listing found automatically; check it and set verified: true."
    registry.save_org(row, listings=[{"url": u} for u in urls], notes=note)
    with session() as s:
        registry.sync_registry(s)
    typer.echo(f"Added {row['ods_code']} {row['name']} ({row['status']}) with {len(urls)} listing page(s)")
    if not row["website"]:
        typer.secho(f"  The NHS directory has no website for it. Run again with --website https://..., or `papers registry add {row['ods_code']} "
                    "--listing <page>` if you know the board papers page.", fg=typer.colors.YELLOW)
    elif not urls:
        typer.secho("  No listing page found: add one in config/sources.yaml or the dashboard's Manage page.", fg=typer.colors.YELLOW)


@registry_app.command("refresh")
def registry_refresh(dry_run: bool = typer.Option(False, help="Show what would change without writing")):
    """Check every organisation against the NHS directory: closures, mergers, successors, new ICBs."""
    changes = registry.refresh_registry(apply=not dry_run)
    for line in changes:
        typer.echo(f"  {line}")
    if changes and not dry_run:
        with session() as s:
            registry.sync_registry(s)
    typer.echo(f"{len(changes)} change(s)" + (" (not written)" if dry_run and changes else ""))


@registry_app.command("check")
def registry_check():
    """Check the config files for mistakes and gaps."""
    problems = registry.check_config()
    for line in problems:
        typer.secho(f"  {line}", fg=typer.colors.YELLOW)
    typer.echo(f"{len(problems)} thing(s) to look at" if problems else "Config files look fine")


def _heal(s, fetcher: Fetcher, org: Organisation, log) -> list[Source]:
    """If every board-paper listing for an organisation keeps failing, look for where it moved to."""
    from .finder import find_listing

    board = [x for x in org.sources if x.enabled and ((x.options or {}).get("type") or BOARD) == BOARD]
    if not board or not org.website or any(x.status in ("ok", "new", "blocked") for x in board):
        return []
    worst = min(x.failures for x in board)
    if worst < settings.HEAL_AFTER or worst % settings.HEAL_AFTER:
        return []
    log("warn", f"listing has failed {worst} runs in a row; looking for where it moved")
    hits = [u for u, _ in find_listing(fetcher, org.website)[:2]]
    new = registry.add_listings(org.ods_code, org.name, hits, "Old listing stopped working; this one was found automatically. Check it and set verified: true.")
    if not new:
        log("warn", "no replacement listing found; fix it on the dashboard's Manage page")
        return []
    added = []
    for url in new:
        src = Source(ods_code=org.ods_code, url=url, options={})
        s.add(src)
        added.append(src)
        log("warn", f"replacement listing found and saved: {url}")
    s.commit()
    return added


def _run_org(code: str, position: str, log: RunLog, fetcher: Fetcher, tax, opts: dict) -> None:
    with session() as s:
        o = s.get(Organisation, code)
        with _PRINT:
            typer.secho(f"[{position}] {o.name}", bold=True)
        try:
            if opts["discover"]:
                dlog = log.for_org(o, "discover", s)
                wanted = [x for x in o.sources if x.enabled and opts["docs"] in ("all", "board" if ((x.options or {}).get("type") or BOARD) == BOARD else "publications")]
                for src in wanted:
                    log.add("new", run_discovery(s, fetcher, src, dlog))
                    s.commit()
                if opts["heal"]:
                    for src in _heal(s, fetcher, o, dlog):
                        log.add("new", run_discovery(s, fetcher, src, dlog))
                        log.add("healed")
                        s.commit()
            if opts["fetch"]:
                log.add("fetched", pipeline.fetch_org(s, fetcher, o, log.for_org(o, "fetch", s), opts["limit"], opts.get("since")))
                s.commit()
            s.commit()
            if opts.get("pool"):
                # Reading and tagging is CPU work: hand it to a process so download threads keep moving.
                out = opts["pool"].submit(_process_job, code, log.run_id).result()
            else:
                out = pipeline.process_org(s, o, tax, log.for_org(o, "analyse", s))
            log.add("analysed", out["analysed"])
        except Exception as e:  # one organisation failing must not stop the rest
            s.rollback()
            log.for_org(o, "run", s)("error", f"{type(e).__name__}: {e}")
            log.add("errors")
        s.commit()


@app.command()
def run(
    org: list[str] | None = typer.Option(None, "--org", "-o", help="ODS code; repeat for several. Default: all."),
    org_type: str | None = typer.Option(None, "--type", help="Organisation type, e.g. mh_trust or icb"),
    docs: str = typer.Option("all", help="board, publications (annual reports, strategies ...) or all"),
    discover: bool = typer.Option(True, help="Read listing pages for new documents"),
    fetch: bool = typer.Option(True, help="Download new documents"),
    heal: bool = typer.Option(True, help="Look for a listing's new address when it keeps failing"),
    limit: int | None = typer.Option(None, help="Maximum downloads per organisation this run"),
    delay: float | None = typer.Option(None, help="Starting seconds between requests to one site; each site then finds its own pace"),
    workers: int = typer.Option(settings.WORKERS, help="Organisations to read and download at once (each site still gets one request at a time)"),
    analyse_workers: int = typer.Option(settings.ANALYSE_WORKERS, help="Processes reading and tagging documents; 0 does it in the download threads"),
):
    """Run the whole pipeline: discover, fetch, extract, analyse."""
    if docs not in ("all", "board", "publications"):
        raise typer.BadParameter("--docs must be board, publications or all")
    opts = {"discover": discover, "fetch": fetch, "heal": heal, "limit": limit, "docs": docs}
    full = not org and not org_type and docs == "all" and discover and fetch
    _collect("run", lambda s: [o.ods_code for o in _orgs(s, org, org_type)], opts, delay, workers, analyse_workers, full)
    tidy_originals()
    save_history(ranking=full)


def _collect(command: str, choose, opts: dict, delay: float | None, workers: int, analyse_workers: int, full: bool = False) -> None:
    """Work through the organisations `choose` returns, several at once. `full` marks a complete weekly collection."""
    settings.ensure_dirs()
    corpus.write_corpus_readme()
    tax = load_taxonomy()
    load_doctypes()
    fetcher = make_fetcher(delay)
    started = utcnow()
    with session() as s:
        registry.sync_registry(s)
        s.commit()
        log = RunLog(s, command)
        n = pipeline.ingest_inbox(s)
        if n:
            typer.echo(f"{n} papers taken from the inbox")
            log.add("ingested", n)
        codes = choose(s)
        s.commit()
        procs = ProcessPoolExecutor(max_workers=analyse_workers) if analyse_workers > 0 and len(codes) > 1 else None
        opts["pool"] = procs
        try:
            with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
                jobs = [pool.submit(_run_org, code, f"{i}/{len(codes)}", log, fetcher, tax, opts) for i, code in enumerate(codes, 1)]
                for job in as_completed(jobs):
                    if job.exception():
                        log.add("errors")
                        typer.secho(f"  worker failed: {job.exception()}", fg=typer.colors.RED)
        finally:
            if procs:
                procs.shutdown()
        pacing = save_pacing(fetcher)
        log.counts |= {"seconds": round((utcnow() - started).total_seconds()), "requests": pacing["requests"],
                       "pushed_back": pacing["throttled"] + pacing["dropped"] + pacing["blocked"], "full": full}
        log.finish()
        typer.secho(f"Done: {log.counts}", bold=True)


@app.command()
def backfill(
    months: int = typer.Option(12, help="How many months back to go"),
    org: list[str] | None = typer.Option(None, "--org", "-o", help="ODS code; repeat for several. Default: all."),
    limit: int = typer.Option(100, help="Maximum downloads per organisation; run it again for the rest"),
    dry_run: bool = typer.Option(False, help="Say what would be downloaded and how big it is likely to be"),
    workers: int = typer.Option(settings.WORKERS, help="Organisations to download at once"),
    analyse_workers: int = typer.Option(settings.ANALYSE_WORKERS, help="Processes reading and tagging documents"),
):
    """Collect older board papers that earlier runs listed but passed over, so trends have something to compare with."""
    since = settings.months_ago(date.today(), months)
    codes = [c.upper() for c in org] if org else None
    with session() as s:
        active = [o.ods_code for o in _orgs(s, codes)]
        found = pipeline.older_papers(s, since, active)
        per_org = dict(found.with_entities(Document.ods_code, func.count()).group_by(Document.ods_code).all())
        typical = s.query(func.avg(Document.bytes)).filter(Document.status == "analysed", Document.doc_type == BOARD).scalar() or 3.5e6
        n = sum(min(c, limit) for c in per_org.values())
        size = n * typical
        typer.echo(f"{sum(per_org.values())} board papers from meetings since {since} at {len(per_org)} organisations; "
                   f"{n} to download now, about {size / 1e9:.1f} GB")
        if dry_run or not n:
            return
        free = shutil.disk_usage(settings.DATA_DIR).free
        if free < size * 1.5:
            typer.secho(f"Only {free / 1e9:.1f} GB of disk space is free. Free some up, or use --limit or fewer --months.", fg=typer.colors.RED)
            raise typer.Exit(1)
        found.update({"status": "discovered", "error": None}, synchronize_session=False)
    try:
        _collect("backfill", lambda s: sorted(per_org), {"discover": False, "fetch": True, "heal": False, "limit": limit, "docs": "board", "since": since},
                 None, workers, analyse_workers)
    finally:
        with session() as s:  # anything not reached goes back to being passed over, so an ordinary run is not held up by it
            s.query(Document).filter(Document.status == "discovered", Document.doc_type == BOARD, Document.meeting_date < settings.SINCE).update(
                {"status": "skipped", "error": f"dated before {settings.SINCE.isoformat()}"}, synchronize_session=False)
            left = pipeline.older_papers(s, since, sorted(per_org)).count()
    typer.echo(f"{left} still to collect; run the same command again to carry on." if left else "Nothing left to collect in that period.")
    tidy_originals()
    save_history()


@app.command()
def national(
    dataset: list[str] | None = typer.Option(None, "--dataset", "-d", help="Dataset key from config/national.yaml; default all"),
    load: bool = typer.Option(True, help="Read organisation-level figures into the database"),
    reload: bool = typer.Option(False, help="Read figures again from files already downloaded (after editing national.yaml)"),
):
    """Download the latest release of each national dataset and load its figures."""
    from . import national as nat

    settings.ensure_dirs()
    fetcher = make_fetcher()
    with session() as s:
        for res in nat.fetch_all(s, fetcher, dataset, load=load, reload=reload):
            colour = typer.colors.RED if res.error else None
            typer.secho(f"  {res.key:<22} {res.message}", fg=colour)
    save_pacing(fetcher, echo=False)
    if load:  # published figures feed the signal rules
        signals()


@app.command()
def ingest():
    """File papers saved by hand into data/inbox/<ODS code>/, then extract and analyse them."""
    settings.ensure_dirs()
    tax = load_taxonomy()
    with session() as s:
        log = RunLog(s, "ingest")
        n = pipeline.ingest_inbox(s, lambda level, msg: typer.echo(f"  {msg}"))
        for o in _orgs(s, None):
            pipeline.process_org(s, o, tax, log.for_org(o, "analyse"))
        log.add("ingested", n)
        log.finish()
    typer.echo(f"{n} papers ingested")


@app.command()
def analyse(org: list[str] | None = typer.Option(None, "--org", "-o"),
            workers: int = typer.Option(settings.ANALYSE_WORKERS, help="Processes tagging documents at once; 0 uses one")):
    """Re-run theme matching on everything already extracted (use after editing the taxonomy)."""
    load_taxonomy()  # stop here, before any work, if the file has a mistake in it
    with session() as s:
        log = RunLog(s, "analyse")
        codes = [o.ods_code for o in _orgs(s, org)]
        s.commit()
        _process_all(codes, log, workers, reanalyse=True)
        log.finish()
        if log.counts.get("errors"):
            typer.secho("Some organisations could not be tagged again; run this command once more.", fg=typer.colors.RED)
            raise typer.Exit(1)
        (settings.DATA_DIR / "themes-changed").unlink(missing_ok=True)
        typer.echo(f"Re-analysed {log.counts.get('analysed', 0)} papers")


@app.command()
def rebuild(workers: int = typer.Option(settings.ANALYSE_WORKERS, help="Processes reading documents at once"),
            use_backup: bool = typer.Option(True, "--history/--no-history", help="Also put back the newest history backup")):
    """Rebuild the database from the documents filed in data/corpus and the newest history backup. Use when
    the database is lost or damaged."""
    settings.ensure_dirs()
    with session() as s:
        registry.sync_registry(s)
        log = RunLog(s, "rebuild")
        out = corpus.restore_documents(s)
        typer.echo(f"{out['restored']} documents restored from the corpus, {out['already']} already recorded, "
                   f"{out['unknown_organisation']} for organisations not in the list, {out['unreadable']} unreadable.")
        newest = history.resolve(None) if use_backup else None
        if newest:  # before the reading starts, so signals keep the dates they were first raised
            _restore(s, newest)
        codes = sorted({code for (code,) in s.query(Document.ods_code).filter(Document.status.in_(["fetched", "extracted"]))})
        _process_all(codes, log, workers)
        log.finish()
    typer.echo(f"Read and tagged {log.counts.get('analysed', 0)} documents. Next: `papers national` for the published figures, "
               "then `papers run` to pick up anything new.")


def _restore(s, path: Path) -> None:
    out = history.restore(s, path)
    typer.echo(f"From {path.name}: {out['ranking_days']} day(s) of rankings, {out['signals']} signals, {out['documents']} documents not on "
               f"disk, {out['runs']} runs and {out['figures']:,} national figures put back.")


@app.command()
def backup():
    """Back up ranking history, signals, passed-over documents, national figures and config to data/backups/.
    Every run and digest does this by itself."""
    path, warning = history.write_backup()
    typer.echo(f"Written: {path} ({path.stat().st_size / 1e6:.1f} MB)")
    if warning:
        typer.secho(f"Check this: {warning}", fg=typer.colors.YELLOW)


@app.command()
def restore(name: str | None = typer.Argument(None, help="Backup file; default: the newest in data/backups/")):
    """Put history from a backup into the database. Only adds what is missing. Config files in the backup are
    not touched: open the zip to get at those."""
    path = history.resolve(name)
    if not path:
        raise typer.BadParameter("no such backup" if name else "there is no history backup yet")
    with session() as s:
        registry.sync_registry(s)
        s.commit()
        _restore(s, path)


@app.command()
def clean(
    originals_older_than: int | None = typer.Option(None, help="Also remove PDFs of board papers older than this many months, keeping their text. "
                                                    "0 removes every PDF that has been read and checked"),
    yes: bool = typer.Option(False, "--yes", help="Delete. Without it, only says what would go"),
):
    """Free disk space: leftovers from earlier runs and, if asked, old original files."""
    with session() as s:
        junk = storage.leftovers(s)
        old = storage.removable_originals(s, originals_older_than)
        for path, size, why in junk:
            typer.echo(f"  {size / 1e6:>8.1f} MB  {path.relative_to(settings.DATA_DIR)}  ({why})")
        typer.echo(f"{sum(x[1] for x in junk) / 1e6:,.0f} MB of leftovers")
        if originals_older_than is not None:
            typer.echo(f"{sum(x[2] for x in old) / 1e6:,.0f} MB in {len(old)} PDFs whose text is saved and checked")
            if todo := len(pipeline.unconverted(s)):
                typer.echo(f"  {todo} papers have not been converted to Markdown yet, so their originals stay: run `papers convert` first")
        if not yes:
            typer.echo("Nothing deleted. Add --yes to delete; it cannot be undone.")
            return
        freed = storage.clear_leftovers(s)
        n, more = storage.remove_originals(s, originals_older_than)
    typer.echo(f"Freed {(freed + more) / 1e6:,.0f} MB" + (f", including {n} PDFs" if n else ""))


@app.command()
def convert(
    org: list[str] | None = typer.Option(None, "--org", "-o", help="ODS code; repeat for several. Default: all."),
    workers: int = typer.Option(settings.ANALYSE_WORKERS, help="Processes reading documents at once"),
):
    """Turn papers collected before this was automatic into formatted Markdown: headings, lists, tables, text
    found in images, and a link to every page. Originals are read, not removed; `papers clean` does that."""
    with session() as s:
        registry.sync_registry(s)
        codes = [o.ods_code for o in _orgs(s, org)]
        s.commit()
        todo = [c for c in codes if pipeline.unconverted(s, c)]
        log = RunLog(s, "convert")
        _process_all(todo, log, workers, convert=True)
        log.finish()
        left = sum(len(pipeline.unconverted(s, c)) for c in todo)
    typer.echo(f"{log.counts.get('analysed', 0)} papers converted" + (f"; {left} could not be and stay as they were" if left else ""))
    tidy_originals()


@app.command()
def weekly():
    """The whole weekly collection: mergers, papers, national figures and the summary. What the schedule runs."""
    try:
        with weekly_job.only_one():
            typer.echo(f"Weekly collection started {utcnow():%Y-%m-%d %H:%M} UTC")
            failed = [" ".join(step) for step in weekly_job.STEPS  # each on its own, so one failing does not stop the rest
                      if subprocess.run([sys.executable, "-m", "paperscraper.cli", *step], cwd=settings.ROOT, check=False).returncode]
    except RuntimeError as e:
        typer.secho(f"Not started: {e}", fg=typer.colors.YELLOW)
        raise typer.Exit(1)
    if failed:
        typer.secho(f"These steps had problems: {', '.join(failed)}", fg=typer.colors.RED)
        raise typer.Exit(1)


@app.command()
def schedule(
    action: str = typer.Argument("status", help="on, off or status"),
    day: str = typer.Option("Monday", help="Day of the week"),
    hour: int = typer.Option(7, min=0, max=23, help="Hour of the day, 0 to 23"),
):
    """Switch the weekly collection on or off (Mac only)."""
    if not weekly_job.supported():
        typer.secho("Only available on a Mac. Elsewhere, have your system's scheduler run `papers weekly`.", fg=typer.colors.YELLOW)
        raise typer.Exit(1)
    if action not in ("on", "off", "status"):
        raise typer.BadParameter("use on, off or status")
    if action == "on":
        if day.capitalize() not in weekly_job.DAYS:
            raise typer.BadParameter(f"--day must be one of {', '.join(weekly_job.DAYS)}")
        weekly_job.turn_on(weekly_job.DAYS.index(day.capitalize()), hour)
    elif action == "off":
        weekly_job.turn_off()
    now = weekly_job.status()
    typer.echo(f"On: every {now['day']} at {now['hour']:02d}:00, or when the Mac next wakes" if now else "Off")
    if now and not now["here"]:
        typer.secho("  It runs a different copy of the tool. `papers schedule on` moves it to this one.", fg=typer.colors.YELLOW)


@app.command()
def ocr(org: list[str] | None = typer.Option(None, "--org", "-o"),
        workers: int = typer.Option(settings.ANALYSE_WORKERS, help="Processes reading documents at once")):
    """Re-read collected documents that have pages with no text, using text recognition, and re-tag them."""
    from . import ocr as reader

    if not reader.available():
        typer.secho("Text recognition is not available on this machine (or PAPERSCRAPER_OCR=off).", fg=typer.colors.YELLOW)
        raise typer.Exit(1)
    with session() as s:
        log = RunLog(s, "ocr")
        q = s.query(Document).filter(Document.status == "analysed", Document.ocr_pages > 0, Document.original_removed.is_(None))
        if org:
            q = q.filter(Document.ods_code.in_([c.upper() for c in org]))
        before = sum(d.ocr_pages for d in q)
        codes = sorted({d.ods_code for d in q})
        for d in q:
            (corpus.doc_dir(d) / corpus.SAVED).unlink(missing_ok=True)  # so that the original is read, not the saved text
        q.update({"status": "fetched"}, synchronize_session=False)
        s.commit()
        _process_all(codes, log, workers)
        log.finish()
        after = s.query(func.coalesce(func.sum(Document.ocr_pages), 0)).filter(Document.status == "analysed").scalar()
    typer.echo(f"{before} pages had no text; {before - after if not org else '?'} now read. {after} pages across the collection still have none (blank or picture pages).")


@app.command()
def digest(days: int = typer.Option(7, help="How many days back to report")):
    """Write the "what changed" summary to data/digests/ and record today's priority ranking."""
    from .digest import write_digest

    path = write_digest(get_engine(), load_taxonomy(), days)
    typer.echo(f"Wrote {path}")
    save_history()


@app.command()
def signals():
    """Rebuild every organisation's signals (after editing the rules or loading national figures)."""
    from .signals import rebuild_signals

    tax, total = load_taxonomy(), 0
    with session() as s:
        for o in s.query(Organisation).filter_by(status="active"):
            total += rebuild_signals(s, o.ods_code, tax)
        s.commit()
    typer.echo(f"{total} signals")


@app.command()
def tidy():
    """Re-apply the current document-type and date rules to everything already collected. Run after
    editing config/document_types.yaml. Documents that no longer qualify move to data/set-aside/."""
    from . import verify

    with session() as s:
        out = verify.tidy(s, load_taxonomy())
    typer.echo(f"{out['retyped']} retyped, {out['redated']} redated, {out['set_aside']} set aside, "
               f"{out['reopened']} passed-over documents reopened (run `papers run` to collect them)")


@app.command()
def status(problems: bool = typer.Option(False, help="Only organisations with something wrong")):
    """Coverage: what has been collected for each organisation and what is failing."""
    with session() as s:
        counts: dict[str, dict[str, int]] = {}
        for code, st, n in s.query(Document.ods_code, Document.status, func.count()).group_by(Document.ods_code, Document.status):
            counts.setdefault(code, {})[st] = n
        latest = dict(s.query(Document.ods_code, func.max(Document.meeting_date)).filter_by(status="analysed", doc_type=BOARD).group_by(Document.ods_code))
        typer.secho(f"{'ODS':<6} {'Organisation':<44} {'analysed':>8} {'waiting':>7} {'failed':>6}  {'latest':<10}  listing", bold=True)
        for o in _orgs(s, None):
            c = counts.get(o.ods_code, {})
            srcs = [x for x in o.sources if x.enabled]
            state = ", ".join(sorted({x.status for x in srcs})) or "no listing URL"
            bad = state != "ok" or c.get("blocked") or not c.get("analysed")
            if problems and not bad:
                continue
            waiting = c.get("discovered", 0) + c.get("fetched", 0) + c.get("extracted", 0)
            failed = c.get("failed", 0) + c.get("blocked", 0)
            line = f"{o.ods_code:<6} {o.name[:44]:<44} {c.get('analysed', 0):>8} {waiting:>7} {failed:>6}  {latest.get(o.ods_code) or '-'!s:<10}  {state}"
            typer.secho(line, fg=typer.colors.YELLOW if bad else None)
        from .verify import without_board_paper

        missing = without_board_paper(s)
        active = s.query(func.count(Organisation.ods_code)).filter_by(status="active").scalar()
        typer.secho(f"\n{active - len(missing)} of {active} organisations have a board agenda or pack from the last three months", bold=True)
        for o in _orgs(s, None):
            if o.ods_code in missing:
                typer.secho(f"  none for {o.ods_code} {o.name}", fg=typer.colors.YELLOW)
        total = s.query(func.count(Document.id)).filter_by(status="analysed").scalar()
        typer.echo(f"\n{total} papers analysed, {s.query(func.count(Mention.id)).scalar()} mentions, "
                   f"{s.query(func.count(Signal.id)).scalar()} signals")


@app.command()
def pack(
    org: str | None = typer.Option(None, "--org", "-o", help="ODS code; default all organisations"),
    theme: str | None = typer.Option(None, help="Theme key (see `papers themes`); default all themes"),
    since: str | None = typer.Option(None, help="Only meetings on or after this date (YYYY-MM-DD)"),
    max_pages: int = typer.Option(150, help="Keep the highest-scoring pages up to this many"),
):
    """Bundle the matching pages into a folder to hand to Claude."""
    tax = load_taxonomy()
    if theme and theme not in tax.themes:
        raise typer.BadParameter(f"unknown theme; choose from: {', '.join(tax.themes)}")
    with session() as s:
        try:
            out = corpus.build_pack(s, tax, org.upper() if org else None, theme, date.fromisoformat(since) if since else None, max_pages)
        except ValueError as e:
            raise typer.BadParameter(str(e))
    typer.echo(f"Pack written to {out}")


@app.command()
def export():
    """Write the per-organisation CSV for CRM import."""
    path = write_crm_csv(get_engine(), load_taxonomy())
    typer.echo(f"Export written to {path}")


@app.command("upload-check")
def upload_check(
    install: bool = typer.Option(False, "--install", help="Run this check by itself before every commit and push from this copy"),
    staged: bool = typer.Option(False, "--staged", help="Only what is about to be committed (used by the commit hook)"),
    pushing: bool = typer.Option(False, "--pushing", help="Only the commits about to be pushed (used by the push hook)"),
):
    """Check that nothing from your private folder (themes, flags, listed words) would be published to git."""
    import sys

    from . import private

    if install:
        try:
            done = private.install()
        except FileExistsError as e:
            typer.secho(str(e), fg=typer.colors.RED)
            raise typer.Exit(1)
        typer.echo("Will check before every " + " and ".join(p.name.removeprefix("pre-") for p in done) + " from this copy")
        return
    if not settings.PRIVATE_DIR.exists():
        typer.echo(f"No {settings.shown(settings.PRIVATE_DIR)} folder here, so there is nothing private to look for")
        return
    found = private.problems(private.staged() if staged else private.pushing(sys.stdin) if pushing else private.in_folder())
    if found:
        typer.secho(f"Stopped: {len(found)} thing(s) from your private folder would be published.", fg=typer.colors.RED, bold=True)
        for line in found[:40]:
            typer.echo(f"  {line}")
        if len(found) > 40:
            typer.echo(f"  ... and {len(found) - 40} more")
        typer.echo(f"Take them out, or if one is harmless add `allow: <word>` to {settings.shown(settings.PRIVATE_DIR / private.WORDS)}")
        raise typer.Exit(1)
    typer.secho("Nothing private would be published", fg=typer.colors.GREEN)


@app.command()
def themes():
    """List theme keys and labels."""
    for key, t in load_taxonomy().themes.items():
        typer.echo(f"{key:<20} {t.label}")


if __name__ == "__main__":
    app()
