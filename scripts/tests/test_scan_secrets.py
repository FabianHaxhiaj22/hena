"""Tests for the privacy scanner. Sample secrets are assembled at runtime so that
this file itself never contains a real-looking email or key."""

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("scan_secrets", ROOT / "scripts" / "scan_secrets.py")
scan = importlib.util.module_from_spec(spec)
sys.modules["scan_secrets"] = scan
spec.loader.exec_module(scan)

AT = "@"


def kinds(line: str, path: str = "app/x.py") -> list[str]:
    return [f.kind for f in scan.scan_line(path, 1, line)]


def test_personal_email_blocked():
    assert kinds("contact: ana.k" + AT + "gmail.com") == ["email address"]


def test_github_noreply_allowed():
    assert kinds("187953086+someone" + AT + "users.noreply.github.com") == []


def test_package_scopes_are_not_emails():
    assert kinds('import x from "' + AT + 'tanstack/react-query"') == []


def test_keys_blocked():
    assert "GitHub token" in kinds("token gh" + "p_" + "a" * 36)
    assert "Anthropic/OpenAI key" in kinds("key = sk-" + "ant-" + "b" * 30)
    assert "private key" in kinds("-----BEGIN " + "PRIVATE KEY-----")
    assert "URL with credentials" in kinds("postgres://user:" + "hunter22" + AT + "db/x")


def test_hardcoded_password_blocked_outside_tests():
    line = 'ADMIN_PASSWORD = "' + "Sekret-2024-abc" + '"'
    assert kinds(line) == ["hard-coded password/secret"]
    assert kinds(line, path="backend/tests/conftest.py") == []
    assert kinds(line + "  # scan:allow") == []


def test_placeholders_and_code_allowed():
    assert kinds("HENA_ADMIN_PASSWORD=change-me-please") == []
    assert kinds("password: str = Field(min_length=1)") == []
    assert kinds("password_hash=hash_password(password)") == []
    assert kinds("secret_key: SecretStr = Field(alias=X)") == []


def test_env_files_blocked():
    assert scan.check_path(".env")
    assert scan.check_path("backend/.env.local")
    assert not scan.check_path(".env.example")


def test_repository_is_clean():
    """No email address, key or password anywhere in the tracked files."""
    if subprocess.run(["git", "rev-parse"], cwd=ROOT, capture_output=True).returncode != 0:
        return  # not a git checkout
    import os

    old = os.getcwd()
    os.chdir(ROOT)
    try:
        findings = scan.scan_all()
    finally:
        os.chdir(old)
    assert findings == [], "\n".join(map(str, findings))


DEPENDABOT = "49699333+dependabot[bot]" + AT + "users.noreply.github.com"
DEPENDABOT_SIGNOFF = "support" + AT + "github.com"
WEB_FLOW = "noreply" + AT + "github.com"
PERSONAL = "ana.k" + AT + "gmail.com"


def commit_kinds(author: str, committer: str = WEB_FLOW, body: str = "") -> list[str]:
    return [f.kind for f in scan.check_commit("abcd1234", author, committer, body)]


def test_dependabot_commit_passes():
    body = "build(deps): bump x from 1 to 2\n\nSigned-off-by: dependabot[bot] <" + DEPENDABOT_SIGNOFF + ">"
    assert commit_kinds(DEPENDABOT, WEB_FLOW, body) == []


def test_personal_email_in_a_commit_is_still_rejected():
    assert commit_kinds(PERSONAL) == ["author email"]
    assert commit_kinds(DEPENDABOT, PERSONAL) == ["committer email"]
    assert commit_kinds(DEPENDABOT, WEB_FLOW, "Co-authored-by: Ana <" + PERSONAL + ">") == ["email address"]


def test_only_the_two_dependabot_addresses_in_full():
    others = [
        "41898282+github-actions[bot]" + AT + "users.noreply.github.com",  # another bot
        "1+dependabot[bot]" + AT + "users.noreply.github.com",  # another id
        "dependabot[bot]" + AT + "users.noreply.github.com",  # no id
        "x" + DEPENDABOT,  # longer local part
        DEPENDABOT + ".example.com",  # longer domain
        "help" + AT + "github.com",
        "noreply" + AT + "anthropic.com",
    ]
    for email in others:
        assert not scan.commit_email_allowed(email), email
        assert commit_kinds(email) == ["author email"], email
        assert commit_kinds(DEPENDABOT, WEB_FLOW, "see " + email) == ["email address"], email


def test_dependabot_addresses_in_a_file_are_still_rejected():
    for email in (DEPENDABOT, DEPENDABOT_SIGNOFF):
        assert kinds("author: " + email) == ["email address"]
        assert kinds("<" + email + ">", "frontend/src/x.test.ts") == ["email address"]


def _git(repo, *args, email=None):
    env = None
    if email:
        import os

        env = {**os.environ, "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": email}
        env |= {"GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": WEB_FLOW}
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def _scan_repo_commits(tmp_path, author_email):
    """End to end: a real commit by ``author_email``, scanned the way CI scans HEAD."""
    import os

    _git(tmp_path, "init", "-q")
    (tmp_path / "f.txt").write_text("x\n")
    _git(tmp_path, "add", "f.txt")
    _git(tmp_path, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "c", email=author_email)
    old = os.getcwd()
    os.chdir(tmp_path)
    try:
        return [f.kind for f in scan.scan_commits("HEAD")]
    finally:
        os.chdir(old)


def test_scan_commits_end_to_end_dependabot_passes(tmp_path):
    assert _scan_repo_commits(tmp_path, DEPENDABOT) == []


def test_scan_commits_end_to_end_personal_email_rejected(tmp_path):
    assert _scan_repo_commits(tmp_path, PERSONAL) == ["author email"]


def test_ai_coauthor_trailers_not_allowed():
    """Commits must credit only the team: no AI-assistant noreply addresses."""
    assert "noreply" + AT + "anthropic.com" not in scan.ALLOWED_COMMIT_EMAILS
    assert "noreply" + AT + "github.com" in scan.ALLOWED_COMMIT_EMAILS
