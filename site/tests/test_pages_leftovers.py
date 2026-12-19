"""A killed run's leftovers must not block the phone sync, or make it claim a push it never did."""
import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import pages_git  # noqa: E402


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repos(tmp_path, monkeypatch):
    # throwaway repos: none of this PC's global git settings or hooks (a profile picker waits for a click)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setattr(pages_git, "time", SimpleNamespace(sleep=lambda _s: None, time=time.time))
    monkeypatch.setattr(pages_git, "use_local_gh", lambda _c: None)
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "gh-pages", str(remote))
    pc, other = tmp_path / "pc", tmp_path / "other"
    for d in (pc, other):
        git(tmp_path, "clone", "-q", str(remote), str(d))
        git(d, "config", "user.name", "t")
        git(d, "config", "user.email", "t@t")
        git(d, "checkout", "-q", "-B", "gh-pages")
        if d is pc:
            (pc / "a.txt").write_text("1")
            pages_git.push(str(pc), "first")
    git(other, "fetch", "-q")
    git(other, "reset", "-q", "--hard", "origin/gh-pages")
    return remote, pc, other


def race(other):
    (other / "b.txt").write_text("theirs")
    git(other, "add", "-A")
    git(other, "commit", "-qm", "theirs")
    git(other, "push", "-q", "origin", "HEAD:gh-pages")


def dead_lock(pc, age):
    lock = pc / ".git" / "AUTO_MERGE.lock"
    lock.write_text("")
    os.utime(lock, (time.time() - age,) * 2)
    return lock


def test_dead_lock_is_cleared_and_both_sides_land(repos):
    remote, pc, other = repos
    race(other)
    lock = dead_lock(pc, 86400)
    (pc / "a.txt").write_text("2")
    pages_git.push(str(pc), "mine")
    assert not lock.exists()
    assert git(remote, "show", "gh-pages:a.txt") == "2" and git(remote, "show", "gh-pages:b.txt") == "theirs"


def test_live_lock_is_kept(repos):
    lock = dead_lock(repos[1], 5)
    pages_git.clear_leftovers(str(repos[1]))
    assert lock.exists()


def test_failed_rebase_is_an_error_not_published(repos, monkeypatch):
    remote, pc, other = repos
    race(other)

    def stopped(target):
        git(target, "checkout", "-q", "FETCH_HEAD")
        return False

    monkeypatch.setattr(pages_git, "rebase_keeping_both", stopped)
    (pc / "a.txt").write_text("2")
    with pytest.raises(SystemExit, match="could not push"):
        pages_git.push(str(pc), "mine")
    assert git(pc, "show", "HEAD:a.txt") == "2"
