"""Double-click test for a build machine: run the Start file in an installed copy and wait for the dashboard.
python packaging/open_and_check.py <installed folder>"""

import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

app, windows = Path(sys.argv[1]), sys.platform == "win32"
start = app / f"Start NHS Board Radar{'.bat' if windows else '.command'}"
env = {**os.environ, "STREAMLIT_SERVER_HEADLESS": "true"}  # no browser on a build machine
env.pop("PYTHONUTF8", None)  # the Start file has to set it
log = Path("start.log")
with log.open("wb") as out:
    # from another folder, since a double-click does not start in the tool's own
    command = f'cmd /d /c ""{start}""' if windows else [str(start)]
    run = subprocess.Popen(command, cwd=Path.home(), env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=not windows)


def answers(path: str) -> bool:
    try:
        return urllib.request.urlopen(f"http://localhost:8501{path}", timeout=3).status == 200
    except OSError:
        return False


began, ok = time.time(), False
while time.time() - began < 720 and run.poll() is None and not ok:
    time.sleep(3)
    ok = answers("/_stcore/health")
print(log.read_text(errors="replace")[-6000:], flush=True)
print(f"{'Opened' if ok else 'DID NOT OPEN'} after {time.time() - began:.0f}s", flush=True)
if ok:
    python = app / (".venv/Scripts/python.exe" if windows else ".venv/bin/python")
    # every dashboard page draws, and the organisation list was loaded
    check = """
import re, pathlib
from streamlit.testing.v1 import AppTest
src = pathlib.Path("dashboard/app.py").read_text(encoding="utf-8")
bad = 0
for n in re.findall(r"st\\.Page\\((\\w+)", src):
    code = re.sub(rf"(st\\.Page\\({n}\\b[^)]*)\\)", r"\\1, default=True)", re.sub(r",\\s*default=True", "", src), count=1)
    f = pathlib.Path("dashboard/_check.py"); f.write_text(code, encoding="utf-8")
    a = AppTest.from_file(str(f.resolve()), default_timeout=60).run()
    print(n, [e.value for e in a.exception] or "ok"); bad += len(a.exception)
f.unlink()
from paperscraper.db import session
from paperscraper.models import Organisation
with session() as s:
    n = s.query(Organisation).filter_by(status="active").count(); print(n, "organisations loaded"); bad += n < 80
raise SystemExit(bool(bad))
"""
    ok = subprocess.run([str(python), "-c", check], cwd=app, env={**env, "PYTHONUTF8": "1"}, check=False).returncode == 0
if ok:
    # collect one paper for one trust, started the way the dashboard's Run tab starts it
    collect = subprocess.Popen([str(python), "-m", "paperscraper.cli", "run", "-o", "RXV", "--docs", "board", "--limit", "1"], cwd=app,
                               env={**env, "PYTHONUTF8": "1"}, stdin=subprocess.DEVNULL)
    (app / "data/dashboard-run.pid").write_text(str(collect.pid))
    ok = collect.wait(timeout=420) == 0
    print("Collected" if ok else "COLLECTION FAILED", flush=True)
    for paper in (app / "data/corpus").rglob("document.md"):
        print(" ", paper.parent.name, f"{paper.stat().st_size:,} bytes")
if windows:
    subprocess.run(["taskkill", "/f", "/t", "/pid", str(run.pid)], check=False, capture_output=True)
else:
    os.killpg(run.pid, signal.SIGTERM)  # the Start file and the dashboard it opened
sys.exit(0 if ok else 1)
