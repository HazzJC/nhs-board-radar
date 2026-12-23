"""Back up what the papers alone cannot bring back, and put it back after a lost database.

`papers rebuild` can read every filed paper again, but not how rankings moved, when a signal was first
raised, which documents were passed over, or what pace each website tolerates. Those tables, the
national figures and the config files go into one small zip, `data/backups/history-<time>.zip`.
"""

from __future__ import annotations

import re
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from sqlalchemy import insert, select

from . import settings
from .models import Document, HostStat, Metric, NationalFile, Organisation, PriorityHistory, Run, RunEvent, Signal, Source

TABLES = (PriorityHistory, Signal, Document, Source, HostStat, Run, RunEvent, NationalFile, Metric)
KEEP_NEWEST = 8  # and, before those, the last one of each month
_NAME = re.compile(r"history-(\d{8})-\d{6}\.zip$")


def backup_dir() -> Path:
    return settings.BACKUP_DIR or settings.DATA_DIR / "backups"


def backups() -> list[Path]:
    """Every history backup, oldest first."""
    return sorted(p for p in backup_dir().glob("history-*.zip") if _NAME.search(p.name))


def _config_files() -> dict[str, Path]:
    """Name inside the backup -> file: the settings in use, and everything in the private folder."""
    used = {settings.ORGS_CSV, settings.SOURCES_YAML, settings.TAXONOMY_YAML, settings.DOCTYPES_YAML, settings.NATIONAL_YAML}
    own = [p for p in settings.PRIVATE_DIR.rglob("*") if p.is_file() and not {".git", "__pycache__"} & set(p.parts)]
    return {f"config/{p.name}": p for p in used if p.exists() and p not in own} | {f"private/{p.relative_to(settings.PRIVATE_DIR).as_posix()}": p for p in own}


def _ranking_days(db: Path) -> int:
    with closing(sqlite3.connect(db)) as c:
        return c.execute("SELECT COUNT(DISTINCT day) FROM priority_history").fetchone()[0]


def _unpack(zf: zipfile.ZipFile, folder: str) -> Path:
    db = Path(folder) / "history.db"
    db.write_bytes(zf.read("history.db"))
    return db


def write_backup() -> tuple[Path, str | None]:
    """Write a backup and clear out old ones. Returns its path and a warning if it holds less history than
    the one before, which usually means the database was lost; nothing old is removed in that case."""
    folder = backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    earlier = backups()
    path = folder / f"history-{datetime.now():%Y%m%d-%H%M%S}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "history.db"
        with closing(sqlite3.connect(settings.DB_PATH, timeout=120, isolation_level=None)) as c:
            c.execute("ATTACH DATABASE ? AS copy", (str(db),))
            c.execute("BEGIN")  # one moment in time across all the tables
            for model in TABLES:
                name = model.__tablename__
                c.execute(f"CREATE TABLE copy.{name} AS SELECT * FROM main.{name}")
            c.execute("COMMIT")
        part = path.with_suffix(".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(db, "history.db")
            for name, f in _config_files().items():
                zf.write(f, name)
        part.replace(path)  # never leave a half-written backup under a real name
        days = _ranking_days(db)
        if earlier:
            with zipfile.ZipFile(earlier[-1]) as zf:
                before = _ranking_days(_unpack(zf, tmp))
            if days < before:
                return path, (f"this database holds {days} day(s) of ranking history but the last backup held {before}. "
                              f"If the database was lost, run `papers restore {earlier[-1].name}`. Older backups were kept.")
    _prune()
    return path, None


def _prune() -> None:
    found = backups()
    keep = set(found[-KEEP_NEWEST:]) | {p for p in {_NAME.search(p.name)[1][:6]: p for p in found}.values()}
    for p in found:
        if p not in keep:
            p.unlink()


def resolve(name: str | None) -> Path | None:
    """The named backup (a path or just the file name), or the newest one."""
    if not name:
        return next(reversed(backups()), None)
    for p in (Path(name), backup_dir() / name):
        if p.is_file():
            return p
    return None


def _rows(c: sqlite3.Connection, model) -> list[dict]:
    """A table's rows from the backup, as the types the database expects. Columns unknown to either side are dropped."""
    have = {r[1] for r in c.execute(f"PRAGMA table_info({model.__tablename__})")}
    cols = [col for col in model.__table__.columns if col.name in have]
    if not cols:
        return []
    from sqlalchemy.dialects.sqlite import dialect

    read = [(col.name, col.type.dialect_impl(dialect()).result_processor(dialect(), None)) for col in cols]
    return [{name: (conv(v) if conv and v is not None else v) for (name, conv), v in zip(read, row)}
            for row in c.execute(f"SELECT {', '.join(col.name for col in cols)} FROM {model.__tablename__}")]


def restore(session, path: Path) -> dict:
    """Merge a backup into the database. Only ever adds: what the database already holds is left alone,
    except that a signal or document seen earlier in the backup gets its earlier date back."""
    out = {"ranking_days": 0, "signals": 0, "documents": 0, "runs": 0, "figures": 0}
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(path) as zf:
            db = _unpack(zf, tmp)
        with closing(sqlite3.connect(db)) as c:
            data = {m: _rows(c, m) for m in TABLES}
    orgs = {code for (code,) in session.query(Organisation.ods_code)}

    have = {(d, o) for d, o in session.query(PriorityHistory.day, PriorityHistory.ods_code)}
    new = [r for r in data[PriorityHistory] if (r["day"], r["ods_code"]) not in have]
    _add(session, PriorityHistory, new)
    out["ranking_days"] = len({r["day"] for r in new})

    hosts = {h for (h,) in session.query(HostStat.host)}
    _add(session, HostStat, [r for r in data[HostStat] if r["host"] not in hosts])

    # Listing pages may have been given new numbers since, so documents are matched to them by address.
    now_id = {(s.ods_code, s.url): s.id for s in session.query(Source)}
    source_id = {r["id"]: now_id.get((r["ods_code"], r["url"])) for r in data[Source]}
    by_key = {(d.ods_code, d.url): d for d in session.query(Document)}
    ids, docs = {d.id for d in by_key.values()}, []
    for r in data[Document]:
        r["source_id"] = source_id.get(r["source_id"])
        doc = by_key.get((r["ods_code"], r["url"]))
        if doc:
            doc.first_seen = min(doc.first_seen, r["first_seen"])
            doc.source_id = doc.source_id or r["source_id"]
            continue
        if r["ods_code"] not in orgs:
            continue
        if r["status"] in ("fetched", "extracted", "analysed"):  # its file is gone: put it back in the queue
            r |= {"status": "discovered", "error": None, "path": None, "fetched_at": None, "analysed_at": None}
        if r["id"] in ids:
            r["id"] = max(ids) + 1
        ids.add(r["id"])
        docs.append(r)
    session.flush()
    _add(session, Document, docs)
    out["documents"] = len(docs)

    raised = {(s.ods_code, s.signal_type, s.key): s for s in session.query(Signal)}
    signals = []
    for r in data[Signal]:
        old = raised.get((r["ods_code"], r["signal_type"], r["key"]))
        if old:
            old.created = min(old.created, r["created"])
            continue
        r["document_id"] = r["document_id"] if r["document_id"] in ids else None
        signals.append({k: v for k, v in r.items() if k != "id"})
    session.flush()
    _add(session, Signal, signals)
    out["signals"] = len(signals)

    known_runs, run_id = {(r.started, r.command) for r in session.query(Run)}, {}
    for r in data[Run]:
        if (r["started"], r["command"]) not in known_runs:
            row = Run(**{k: v for k, v in r.items() if k != "id"})
            session.add(row)
            session.flush()
            run_id[r["id"]] = row.id
    _add(session, RunEvent, [{k: v for k, v in r.items() if k != "id"} | {"run_id": run_id[r["run_id"]]}
                             for r in data[RunEvent] if r["run_id"] in run_id])
    out["runs"] = len(run_id)

    if not session.execute(select(Metric.id).limit(1)).first() and not session.execute(select(NationalFile.id).limit(1)).first():
        _add(session, NationalFile, data[NationalFile])
        _add(session, Metric, data[Metric])
        out["figures"] = len(data[Metric])
    session.commit()
    return out


def _add(session, model, rows: list[dict]) -> None:
    if rows:
        session.execute(insert(model), rows)

