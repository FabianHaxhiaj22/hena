# Security policy

Hëna is a university project that runs **only on synthetic data**. It holds no real
tenders, companies or people, and it is not deployed on the public internet. Security
reports are still welcome.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private reporting instead:
**Security → Report a vulnerability** on this repository
(<https://github.com/FabianHaxhiaj22/hena/security/advisories/new>).

Include what you found, how to reproduce it, and what an attacker could do with it. We
aim to answer within 7 days. This is a student project, so there is no bug bounty.

If you find a **secret** (key, token, password) in the code or history, report it the
same way. We will revoke it first and clean the history second.

## Supported versions

Only the latest `main` is maintained.

## What is in place

| Area | Measure |
|---|---|
| Secrets | Only in `.env` (gitignored). Pre-commit and pre-push hooks and CI ([scripts/scan_secrets.py](scripts/scan_secrets.py)) block keys, tokens, passwords, emails and `.env` files. Before the repository was made public, the history of every branch and pull request was scanned with gitleaks and searched for the actual secret values: none found. |
| Configuration | The backend refuses to start without `DATABASE_URL`, or with a missing, placeholder (`change-me…`) or repetitive `HENA_SECRET_KEY`. The error names the setting, never the value. |
| Data | Synthetic only. Tests fail if a real institution, place or company name, or a real NIPT, appears in the data or the UI. Answer keys and seeds never enter the repository or the backend container. |
| Accounts | Invite-only. Argon2 password hashes, one-time passwords shown once, and a forced password change at first login: until then every other endpoint answers 403. Failed logins lock the username after 5 in 5 minutes, and the client address after 20 in 5 minutes, whatever usernames it tries (HTTP 429). |
| Sessions | HttpOnly, SameSite=Strict cookie; state-changing requests need a custom header and an allowed `Origin` (CSRF). |
| Network | Only the frontend (5173) listens on all interfaces, meant for a private LAN / Tailscale. The API, Postgres, Prometheus and Grafana bind to `127.0.0.1`; the metrics port and exporters are not published at all. |
| Monitoring | Grafana admin credentials come from `.env`; anonymous access, sign-up and basic auth are off. |
| Identities | Commits use GitHub noreply addresses only. |
| Dependencies | `npm audit` and `pip-audit` clean. Docker images scanned with Trivy: the production frontend image has no high or critical findings; the backend's remaining ones are Debian packages without a fix yet. |

## Known limitations

- The Docker setup is a **development** stack over plain HTTP (Vite dev server). Don't
  expose it to the internet; a deployment would need TLS, the production frontend image
  (nginx) and `HENA_COOKIE_SECURE=true`.
- The login throttle lives in the API process's memory: a restart clears it, and several
  API processes would each keep their own count.
- The Postgres exporter connects with the application's database user. A dedicated
  read-only `pg_monitor` role would be better outside local development.
