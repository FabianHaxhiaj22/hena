"""End-to-end test of scripts/set-author and the prepare-commit-msg hook in a
throwaway repository: the author is the active member, the committer stays
pinned, and every other member is credited exactly once."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NOREPLY = "users.noreply.github.com"
TEAM = {
    "fabian": "Fabian Haxhiaj",
    "avni": "Avni Zeneli",
    "arbi": "Arbi Varvarica",
}

pytestmark = pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX sh")


def run(repo: Path, *cmd: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(cmd), cwd=repo, check=check, capture_output=True, text=True, encoding="utf-8"
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / ".githooks", tmp_path / ".githooks")
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "set-author", tmp_path / "scripts" / "set-author")
    shutil.copy(ROOT / "scripts" / "scan_secrets.py", tmp_path / "scripts" / "scan_secrets.py")
    run(tmp_path, "git", "init", "-q", "-b", "main")
    run(tmp_path, "git", "config", "core.hooksPath", ".githooks")
    run(tmp_path, "sh", "scripts/set-author", "--committer", "fabian")
    return tmp_path


def commit_as(repo: Path, member: str, message: str = "work", *extra: str) -> None:
    out = run(repo, "sh", "scripts/set-author", member).stdout
    assert f"Now working: {TEAM[member]}" in out
    with (repo / "f.txt").open("a", encoding="utf-8") as fh:
        fh.write(member + "\n")
    run(repo, "git", "add", "f.txt")
    run(repo, "git", "commit", "-q", "-m", message, *extra)


def last(repo: Path) -> tuple[str, str, list[str]]:
    fmt = "%an%x00%cn%x00%(trailers:key=Co-authored-by,valueonly,separator=%x01)"
    author, committer, trailers = run(repo, "git", "log", "-1", f"--format={fmt}").stdout.split(
        "\x00"
    )
    names = [t.split(" <")[0] for t in trailers.strip().split("\x01") if t.strip()]
    return author, committer, names


@pytest.mark.parametrize("member", list(TEAM))
def test_author_is_active_member_and_others_are_credited(repo: Path, member: str):
    commit_as(repo, member)
    author, committer, coauthors = last(repo)
    assert author == TEAM[member]
    assert committer == "Fabian Haxhiaj"
    assert sorted(coauthors) == sorted(n for k, n in TEAM.items() if k != member)


def test_no_duplicate_trailers(repo: Path):
    pre = f"Co-authored-by: Avni Zeneli <193510836+Duke-sketch@{NOREPLY}>"
    commit_as(repo, "arbi", "work", "-m", pre)
    run(repo, "git", "commit", "-q", "--amend", "--no-edit")
    _, _, coauthors = last(repo)
    assert sorted(coauthors) == ["Avni Zeneli", "Fabian Haxhiaj"]


def test_existing_author_kept_on_amend_and_self_credit_dropped_on_reset(repo: Path):
    commit_as(repo, "arbi")
    run(repo, "sh", "scripts/set-author", "avni")
    run(repo, "git", "commit", "-q", "--amend", "--no-edit")
    assert last(repo)[0] == "Arbi Varvarica"  # amend never changes the author
    run(repo, "git", "commit", "-q", "--amend", "--no-edit", "--reset-author")
    author, _, coauthors = last(repo)
    assert author == "Avni Zeneli"
    assert sorted(coauthors) == ["Arbi Varvarica", "Fabian Haxhiaj"]


def test_unknown_member_rejected(repo: Path):
    r = run(repo, "sh", "scripts/set-author", "someone", check=False)
    assert r.returncode == 2
    assert "fabian|avni|arbi" in r.stderr


def guard(repo: Path, command: str) -> str:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    return subprocess.run(
        ["sh", "scripts/set-author", "--check-commit"],
        cwd=repo,
        input=payload,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def test_commit_guard_requires_set_author_in_session(repo: Path):
    run(repo, "sh", "scripts/set-author", "--session-start")
    for cmd in ("git commit -m x", "git add f && git commit", "git -c a=b commit --amend"):
        assert '"permissionDecision":"deny"' in guard(repo, cmd), cmd
    # Unrelated commands are never blocked, even when they mention "commit".
    for cmd in ("git status", "echo confirm before first commit", "git commit-tree x"):
        assert guard(repo, cmd) == "", cmd
    run(repo, "sh", "scripts/set-author", "avni")
    assert guard(repo, "git commit -m x") == ""
