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


def test_ai_coauthor_trailers_not_allowed():
    """Commits must credit only the team: no AI-assistant noreply addresses."""
    assert "noreply" + AT + "anthropic.com" not in scan.ALLOWED_COMMIT_EMAILS
    assert "noreply" + AT + "github.com" in scan.ALLOWED_COMMIT_EMAILS
