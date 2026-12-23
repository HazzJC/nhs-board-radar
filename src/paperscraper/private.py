"""Keep your own themes and flags out of a shared copy of the project.

Files in private/ (which git ignores) are used instead of the ones of the same name in config/. The check
here compares what git would publish with what is in that folder, and stops a commit or push that would give
any of it away: the names of your themes and flags, a search term copied into the shared themes file, or any
word listed in private/never-publish.txt.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

import yaml

from . import settings
from .analyse import _phrase

SHARED = "config/taxonomy.yaml"
WORDS = "never-publish.txt"
# Kinds of rule and built-in names: part of the tool, whoever's flags use them.
_BUILT_IN = {"theme", "together", "money", "surge", "new_focus", "combined", "metric"}
_OURS = "# Added by `papers upload-check --install`"


def _git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(settings.ROOT), *args], capture_output=True, check=True).stdout


def _names(*args: str) -> list[str]:
    return [n for n in _git(*args, "-z").decode().split("\0") if n]


# What to look at: (where it was found, path, content) for each file.
def in_folder() -> Iterable[tuple[str, str, bytes]]:
    """Every file git would publish if everything here were committed now."""
    for name in _names("ls-files", "--cached", "--others", "--exclude-standard"):
        path = settings.ROOT / name
        if path.is_file():
            yield "", name, path.read_bytes()


def staged() -> Iterable[tuple[str, str, bytes]]:
    for name in _names("diff", "--cached", "--name-only", "--diff-filter=d"):
        yield "", name, _git("show", f":{name}")


def pushing(lines: Iterable[str]) -> Iterable[tuple[str, str, bytes]]:
    """Every commit a push would send, from the lines git gives a pre-push hook. Each one is looked at, since
    something added and later removed is still published."""
    for line in lines:
        parts = line.split()
        if len(parts) != 4 or not parts[1].strip("0"):  # a deleted branch sends nothing
            continue
        there = [f"^{parts[3]}"] if parts[3].strip("0") else []
        if there and subprocess.run(["git", "-C", str(settings.ROOT), "cat-file", "-e", parts[3]], check=False, capture_output=True).returncode:
            there = []  # the remote has moved on to something never fetched
        for commit in _git("rev-list", parts[1], *there, "--not", "--remotes").decode().split():
            where = commit[:7]
            yield where, "commit message", _git("show", "-s", "--format=%B", commit)
            for name in _names("diff-tree", "-r", "-m", "--root", "--no-commit-id", "--name-only", "--diff-filter=d", commit):
                yield where, name, _git("show", f"{commit}:{name}")


def _terms(raw: dict) -> set[str]:
    return {str(t).lower() for theme in (raw.get("themes") or {}).values() for t in [*(theme.get("terms") or []), *(theme.get("acronyms") or [])]}


def _listed() -> tuple[list[str], set[str]]:
    """(words never to publish, words allowed after all) from never-publish.txt."""
    path = settings.PRIVATE_DIR / WORDS
    lines = [line.split("#")[0].strip() for line in path.read_text().splitlines()] if path.exists() else []
    return [w for w in lines if w and not w.startswith("allow:")], {w[6:].strip().lower() for w in lines if w.startswith("allow:")}


def _published() -> dict:
    """The shared themes file as it already is on the remote: what is in it is no longer private."""
    done = subprocess.run(["git", "-C", str(settings.ROOT), "show", f"refs/remotes/origin/HEAD:{SHARED}"], check=False, capture_output=True)
    return (yaml.safe_load(done.stdout) or {}) if done.returncode == 0 else {}


def _named(raw: dict) -> list[str]:
    """Theme and flag names. A one-word name such as "digital" is everyday language; a longer one is recognisably yours."""
    names = [w for part in ("themes", "signals") for key, item in (raw.get(part) or {}).items() for w in (key, item.get("label") or "")]
    return [w for w in names if re.search(r"[\s_]", w) and w not in _BUILT_IN]


def rules() -> tuple[re.Pattern | None, set[str]]:
    """(anything that must not appear in any file, search terms that must not appear in the shared themes)."""
    own = settings.PRIVATE_DIR / "taxonomy.yaml"
    raw = yaml.safe_load(own.read_text()) if own.exists() else {}
    words, allowed = _listed()
    public = _published()
    known = set(_named(public))
    words += [w for w in _named(raw) if w not in known]
    words = [w for w in dict.fromkeys(words) if w.lower() not in allowed]
    found = re.compile("|".join(_phrase(w) for w in sorted(words, key=len, reverse=True)), re.IGNORECASE) if words else None
    return found, _terms(raw) - allowed - _terms(public)


def problems(files: Iterable[tuple[str, str, bytes]]) -> list[str]:
    pattern, terms = rules()
    out: list[str] = []
    for commit, name, content in files:
        where = f"{name} (commit {commit})" if commit else name
        path = settings.ROOT / name
        if path.is_relative_to(settings.PRIVATE_DIR) or re.fullmatch(r"config/.*\.local\.yaml", name):
            out.append(f"{where}: a private file")
            continue
        text = content.decode("utf-8", errors="ignore")
        if pattern:
            if m := pattern.search(name):
                out.append(f"{where}: the file's name contains '{m.group(0)}'")
            for m in pattern.finditer(text):  # the whole text at once: a phrase can run over the end of a line
                out.append(f"{where}, line {text.count(chr(10), 0, m.start()) + 1}: '{' '.join(m.group(0).split())}'")
        if name == SHARED and terms:
            try:
                same = _terms(yaml.safe_load(text) or {}) & terms
            except (yaml.YAMLError, AttributeError):
                same = set()
                out.append(f"{where}: could not be read, so its search terms were not compared")
            out += [f"{where}: '{t}' is also one of your private search terms" for t in sorted(same)]
    return out


def install() -> list[Path]:
    """Make git run the check before every commit and push from this copy. Another tool's hook is left alone."""
    folder = settings.ROOT / _git("rev-parse", "--git-path", "hooks").decode().strip()
    folder.mkdir(parents=True, exist_ok=True)
    command = Path(sys.executable).parent / "papers"
    done = []
    for hook, option in (("pre-commit", "--staged"), ("pre-push", "--pushing")):
        path = folder / hook
        if path.exists() and _OURS not in path.read_text():
            raise FileExistsError(f"{path} already exists. Add this line to it yourself: \"{command}\" upload-check {option}")
        path.write_text(f'#!/bin/sh\n{_OURS}. Stops private themes and flags being published.\nexec "{command}" upload-check {option}\n')
        path.chmod(0o755)
        done.append(path)
    return done
