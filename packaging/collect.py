"""Gather the files a release download needs: python packaging/collect.py mac|windows <empty folder>"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
LEAVE_OUT = (".github/", "tests/", "packaging/", ".gitattributes", ".gitignore", "docs/make_graphics.py")

system, out = sys.argv[1], Path(sys.argv[2])
other = {"mac": ".bat", "windows": ".command"}[system]
names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout.decode().split("\0")
kept = [n for n in names if n and not n.startswith(LEAVE_OUT) and not n.endswith(other)]
for name in kept:
    target = out / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / name, target)
print(f"{len(kept)} files for {system}")
