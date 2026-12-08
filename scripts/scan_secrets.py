#!/usr/bin/env python3
"""Privacy & secret scanner for the Hëna repository.

Blocks email addresses, API keys/tokens, private keys, hard-coded passwords and
.env files from entering git history.

  python scripts/scan_secrets.py --staged          # pre-commit: lines being added
  python scripts/scan_secrets.py --all             # every tracked file (CI)
  python scripts/scan_secrets.py --commits A..B    # pre-push: identities + messages

The only email addresses allowed are GitHub noreply addresses
(<id>+<user>@users.noreply.github.com). Commit metadata (author, committer, message)
may also carry exactly three GitHub identities, matched in full: the web-merge noreply
address, and Dependabot's author and Signed-off-by addresses. No other bot or address is
allowed, and in files all three are blocked like any other address. Matches are printed
redacted, never in full.

Fake passwords used by tests are allowed only in test files (tests/, *.test.ts[x]);
email and key patterns apply everywhere.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass

# The local part admits [ and ] so bot addresses ("...[bot]@...") are found, not skipped.
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\[\]-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
ALLOWED_EMAIL_RE = re.compile(r"^[0-9]+\+[A-Za-z0-9-]+@users\.noreply\.github\.com$", re.I)
# Allowed only in commit metadata (author/committer/trailers), never in files.
# (Assembled at runtime so this file itself contains no email address.)
# Exactly these, matched in full. AI-assistant co-author trailers and other bots are rejected.
ALLOWED_COMMIT_EMAILS = {
    "noreply" + "@" + "github.com",  # GitHub web merges (committer)
    "49699333+dependabot[bot]" + "@" + "users.noreply.github.com",  # Dependabot (author)
    "support" + "@" + "github.com",  # Dependabot's Signed-off-by trailer
}


def commit_email_allowed(email: str) -> bool:
    """A personal GitHub noreply address, or exactly one of ALLOWED_COMMIT_EMAILS."""
    return bool(ALLOWED_EMAIL_RE.match(email)) or email.lower() in ALLOWED_COMMIT_EMAILS

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("Anthropic/OpenAI key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    (
        "URL with credentials",
        # Placeholders like `<password>` or `${VAR}` are not credentials.
        re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:(?![<$])([^/\s:@]{6,})@", re.I),
    ),
]

PASSWORD_ASSIGN_RE = re.compile(
    r"""(?ix)
    (?:password|passwd|pwd|secret|api[_-]?key|access[_-]?key|token|secret[_-]?key)
    [A-Za-z0-9_]*\s*[:=]\s*["']?([^\s"'`#,;]{8,})""",
)
PLACEHOLDER_RE = re.compile(
    r"(?i)^(\$\{?|<|%|\{\{|change|example|placeholder|your|xxx|\*+|none|null|false|true|"
    r"process\.env|os\.environ|settings\.|s\.|self\.|body\.|get_|[A-Z_]+$)"
)
# Values that are code, not literals (e.g. `password=password`, `token: str`).
CODE_VALUE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*(\[.*\]?)?(\(.*)?\)?$")
# Shell/templating expressions are not literal secrets.
EXPR_RE = re.compile(r"\$\(|\$\{|^\.\*")

ENV_FILE_RE = re.compile(r"(^|/)\.env(\.[A-Za-z0-9_-]+)?$")
SKIP_FILE_RE = re.compile(r"(^|/)(package-lock\.json|.*\.(png|jpg|jpeg|gif|ico|woff2?|pdf))$")
TEST_FILE_RE = re.compile(r"(^|/)(tests?/|.*\.test\.tsx?$|.*_test\.py$|conftest\.py$)")


@dataclass
class Finding:
    where: str
    kind: str
    sample: str

    def __str__(self) -> str:
        return f"  {self.where}: {self.kind}: {self.sample}"


def redact(s: str) -> str:
    s = s.strip()
    if len(s) <= 6:
        return "***"
    return s[:3] + "..." + "*" * 4 + s[-2:]


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout


def scan_line(path: str, lineno: int | str, line: str) -> list[Finding]:
    out: list[Finding] = []
    where = f"{path}:{lineno}"
    for m in EMAIL_RE.finditer(line):
        if not ALLOWED_EMAIL_RE.match(m.group(0)):
            out.append(Finding(where, "email address", redact(m.group(0))))
    allowed = "scan:allow" in line
    for name, pat in SECRET_PATTERNS:
        if allowed and name == "URL with credentials":
            continue  # e.g. throwaway CI database URL, explicitly marked
        for m in pat.finditer(line):
            out.append(Finding(where, name, redact(m.group(0))))
    if not TEST_FILE_RE.search(path) and "scan:allow" not in line:
        for m in PASSWORD_ASSIGN_RE.finditer(line):
            value = m.group(1)
            if PLACEHOLDER_RE.match(value) or CODE_VALUE_RE.match(value) or EXPR_RE.search(value):
                continue
            out.append(Finding(where, "hard-coded password/secret", redact(value)))
    return out


def check_path(path: str) -> list[Finding]:
    if ENV_FILE_RE.search(path) and not path.endswith(".env.example"):
        return [Finding(path, ".env file must never be committed", path)]
    return []


def scan_staged() -> list[Finding]:
    findings: list[Finding] = []
    for path in git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines():
        findings += check_path(path)
    diff = git("diff", "--cached", "-U0", "--no-color", "--diff-filter=ACMR")
    path, lineno = "", 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else raw[4:]
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            lineno = int(m.group(1)) if m else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            if not SKIP_FILE_RE.search(path):
                findings += scan_line(path, lineno, raw[1:])
            lineno += 1
    return findings


def scan_all() -> list[Finding]:
    findings: list[Finding] = []
    for path in git("ls-files").splitlines():
        findings += check_path(path)
        if SKIP_FILE_RE.search(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                for i, line in enumerate(fh, 1):
                    findings += scan_line(path, i, line)
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
    return findings


def scan_commits(rev_range: str) -> list[Finding]:
    findings: list[Finding] = []
    # rev_range may hold several rev args, e.g. "<sha> --not --remotes" for a new branch.
    log = git("log", "--format=%H%x00%ae%x00%ce%x00%B%x1e", *rev_range.split())
    for entry in filter(None, (e.strip() for e in log.split("\x1e"))):
        sha, author, committer, body = entry.split("\x00", 3)
        findings += check_commit(sha[:8], author, committer, body)
    return findings


def check_commit(short: str, author: str, committer: str, body: str) -> list[Finding]:
    """The identities and the message of one commit."""
    findings: list[Finding] = []
    for role, email in (("author", author), ("committer", committer)):
        if not commit_email_allowed(email):
            findings.append(Finding(f"commit {short}", f"{role} email", redact(email)))
    for m in EMAIL_RE.finditer(body):
        if not commit_email_allowed(m.group(0)):
            findings.append(Finding(f"commit {short} message", "email address", redact(m.group(0))))
    for name, pat in SECRET_PATTERNS:
        for m in pat.finditer(body):
            findings.append(Finding(f"commit {short} message", name, redact(m.group(0))))
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--staged", action="store_true")
    g.add_argument("--all", action="store_true")
    g.add_argument("--commits", metavar="RANGE", help='e.g. "A..B" or "<sha> --not --remotes"')
    args = ap.parse_args(argv)

    if args.staged:
        findings, what = scan_staged(), "staged changes"
    elif args.all:
        findings, what = scan_all(), "tracked files"
    else:
        findings, what = scan_commits(args.commits), f"commits {args.commits}"

    if findings:
        print(
            f"[FAIL] Privacy scan FAILED on {what} ({len(findings)} finding(s)):", file=sys.stderr
        )
        for f in findings:
            print(str(f), file=sys.stderr)
        print(
            "\nRemove the value (use .env for secrets; GitHub noreply addresses only).\n"
            "For a deliberate fake value outside tests, add the comment 'scan:allow' to the line.",
            file=sys.stderr,
        )
        return 1
    print(f"[ OK ] Privacy scan passed ({what}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
