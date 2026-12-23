"""Private themes and flags are used here and never published."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from paperscraper import history, private, settings

MINE = """themes:
  secret_plans: {label: Our secret plans, terms: [hush project, vacancy rate]}
  digital: {label: Digital, terms: [gadget]}
signals:
  new_focus: {label: Fresh interest, rule: new_focus}
"""


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "copy"
    (root / "config").mkdir(parents=True)
    (root / "private").mkdir()
    (root / ".gitignore").write_text("private/\n")
    (root / "config/taxonomy.yaml").write_text("themes:\n  staff: {label: Staff, terms: [safe staffing]}\n")
    (root / "private/taxonomy.yaml").write_text(MINE)
    (root / "private/never-publish.txt").write_text("# a comment\nAcme Health   # us\n")
    monkeypatch.setattr(settings, "ROOT", root)
    monkeypatch.setattr(settings, "PRIVATE_DIR", root / "private")

    def git(*args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "core.hooksPath=/dev/null", *args],
                              cwd=root, check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    return root, git


def test_a_clean_copy_passes_and_everyday_words_do_not_count(repo):
    root, _ = repo
    (root / "notes.md").write_text("Digital plans, new_focus rules and gadgets are all fine here.")
    assert private.problems(private.in_folder()) == []


def test_names_listed_words_and_copied_terms_are_caught(repo):
    root, git = repo
    (root / "notes.md").write_text("Fine.\nBuilt for ACME-Health and secret_plans.\nOur Secret Plans; fresh\ninterest")
    (root / "config/taxonomy.yaml").write_text("themes:\n  staff: {label: Staff, terms: [Vacancy rate]}\n")
    found = "\n".join(private.problems(private.in_folder()))
    for expected in ("line 2: 'ACME-Health'", "line 2: 'secret_plans'", "line 3: 'Our Secret Plans'", "line 3: 'fresh interest'",
                     "'vacancy rate' is also one of your private search terms"):
        assert expected in found
    with (root / "private/never-publish.txt").open("a") as f:
        f.write("allow: vacancy rate\n")
    assert "vacancy rate" not in "\n".join(private.problems(private.in_folder()))
    git("add", "-f", "private/taxonomy.yaml")  # forced past .gitignore
    assert "private/taxonomy.yaml: a private file" in private.problems(private.staged())


def test_what_is_already_published_is_not_private(repo):
    root, git = repo
    (root / "private/taxonomy.yaml").write_text(MINE + "\n")
    (root / "config/taxonomy.yaml").write_text(MINE)  # a private copy usually starts as the shared file
    assert private.problems(private.in_folder())
    git("add", ".")
    git("commit", "-qm", "Shared themes")
    git("update-ref", "refs/remotes/origin/HEAD", "HEAD")
    assert private.problems(private.in_folder()) == []


def test_a_push_is_checked_commit_by_commit(repo):
    root, git = repo
    git("add", ".")
    git("commit", "-qm", "First")
    first = git("rev-parse", "HEAD")
    (root / "a.txt").write_text("Acme Health")
    git("add", ".")
    git("commit", "-qm", "Second")
    git("rm", "-q", "a.txt")
    git("commit", "-qm", "Remove it for Acme Health")
    last = git("rev-parse", "HEAD")
    assert private.problems(private.in_folder()) == []  # gone from the files, but still in what a push would send
    found = private.problems(private.pushing([f"refs/heads/main {last} refs/heads/main {first}\n"]))
    assert len(found) == 2 and "a.txt" in found[1] and "commit message" in found[0]
    assert private.problems(private.pushing([f"refs/heads/main {first} refs/heads/main {'0' * 40}\n"])) == []
    assert private.problems(private.pushing([f"(delete) {'0' * 40} refs/heads/main {last}\n"])) == []


def test_the_hooks_are_installed_once_and_leave_others_alone(repo):
    root, _ = repo
    assert [p.name for p in private.install()] == ["pre-commit", "pre-push"] == [p.name for p in private.install()]
    assert os.access(root / ".git/hooks/pre-push", os.X_OK)
    (root / ".git/hooks/pre-commit").write_text("#!/bin/sh\necho mine\n")
    with pytest.raises(FileExistsError):
        private.install()
    assert "mine" in (root / ".git/hooks/pre-commit").read_text()


def test_private_files_replace_the_shared_ones_and_are_backed_up(repo, tmp_path):
    root, _ = repo
    ask = "from paperscraper import settings as s; print(s.shown(s.TAXONOMY_YAML), s.shown(s.DOCTYPES_YAML))"

    def used(**env):
        return subprocess.run([sys.executable, "-c", ask], env={**os.environ, "PAPERSCRAPER_ROOT": str(root), **env}, check=True,
                              capture_output=True, text=True).stdout.split()

    assert used() == ["private/taxonomy.yaml", "config/document_types.yaml"]
    assert used(PAPERSCRAPER_PRIVATE="none") == ["config/taxonomy.yaml", "config/document_types.yaml"]
    assert {"private/taxonomy.yaml", "private/never-publish.txt"} <= set(history._config_files())
