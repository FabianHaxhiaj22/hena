# Hëna

**Tregues rreziku në prokurimet publike të shëndetësisë në Shqipëri.**

Hëna audits public procurement tenders in Albania's health sector (since 2016) and
ranks them by risk signals (single bidder, bids close to the ceiling, short
deadlines, repeat winners, upheld KPP appeals, unit prices above the subsector
median, …). It is a university AI course project.

> **Rezultati tregon sinjale rreziku, jo provë korrupsioni.**
> The platform shows *risk indicators* ("tregues rreziku"), never accusations.

## Data provenance

Every value carries an origin, shown as a badge in the UI:

| Origin | Badge | Meaning |
|---|---|---|
| `real` | **Real** | Public data, copied from the source and never altered. Stored with its source URL and the cached raw response. |
| `derived` | **E nxjerrë nga dokumenti** | Computed from real documents; the evidence (page + extracted text) is stored. |
| `simulated` | **I simuluar** | Only in Sandbox mode, where institutions and companies are anonymized ("Spitali A", "Kompania B"). Never shown next to a real name. |

A separate **Demo** dataset of fictional entities with planted anomalies is used for tests.
Names of individual people (owners, officials) are never stored or displayed. See
[docs/data-model.md](docs/data-model.md).

## Team

| Member | GitHub | Role |
|---|---|---|
| Fabian Haxhiaj | [@FabianHaxhiaj22](https://github.com/FabianHaxhiaj22) | Data pipeline, cloud, graph analysis (repo owner) |
| Avni Zeneli | [@Duke-sketch](https://github.com/Duke-sketch) | Risk model and validation |
| Arbi Varvarica | [@A4bi](https://github.com/A4bi) | LLM and platform |

Workflow, branches and reviews: [CONTRIBUTING.md](CONTRIBUTING.md).

## Repository layout

```
pipeline/   Python data + AI pipeline (crawling, cleaning, models)
backend/    FastAPI API, SQLAlchemy models, Alembic migrations
frontend/   React + Vite + TypeScript + Tailwind (Albanian UI)
docs/       Data model, methodology, reports
scripts/    Repo tooling (privacy/secret scanner)
.githooks/  Shared git hooks (co-author trailers, privacy checks)
```

## 1. Privacy setup (required for every teammate, once per clone)

We never commit personal emails, phones or addresses. Git identities use GitHub
**noreply** addresses only.

1. On GitHub → **Settings → Emails**, turn on
   **"Keep my email addresses private"** and
   **"Block command line pushes that expose my email"**.
2. Find your noreply address (`<id>+<username>@users.noreply.github.com`):
   ```sh
   gh api users/<your-username> --jq .id      # prints your numeric id
   ```
3. In your clone, set the identity **locally** and enable the shared hooks:
   ```sh
   git config user.name  "Your Name"
   git config user.email "<id>+<username>@users.noreply.github.com"
   git config core.hooksPath .githooks
   ```

   Instead of the two `user.*` lines, team members can run `scripts/set-author <fabian|avni|arbi>`.
   Each commit must be authored by the member who did the work. See
   [CONTRIBUTING.md → Authorship](CONTRIBUTING.md#authorship-who-did-the-work-is-the-author).

The hooks in [.githooks/](.githooks/) then:

* **prepare-commit-msg** – adds `Co-authored-by:` trailers for every team member who
  is not the commit's author (no duplicates), so every commit credits all three of us.
* **pre-commit** – refuses a non-noreply author or committer and scans the staged changes for
  email addresses, API keys, tokens, private keys, hard-coded passwords and `.env` files.
* **pre-push** – scans all tracked files plus the author/committer/trailer emails of
  the commits being pushed; the push is aborted on any finding.

CI runs the same scanner ([scripts/scan_secrets.py](scripts/scan_secrets.py)) on every push.

Secrets live only in `.env` (gitignored). Copy [.env.example](.env.example) and fill it in.

## 2. Run locally with Docker (recommended)

```sh
cp .env.example .env        # set POSTGRES_PASSWORD, HENA_SECRET_KEY, HENA_ADMIN_*
docker compose up --build
```

* App: <http://localhost:5173> — API: <http://localhost:8000/api/health>
* The **first admin** is created from `HENA_ADMIN_USERNAME` / `HENA_ADMIN_PASSWORD` on the
  first start (only while no users exist) and must change the password at first login.
* The admin creates every other account under **Përdoruesit** (roles: admin / analyst /
  viewer). The generated password is shown **once**; only its Argon2 hash is stored.

## Team access: LAN and Tailscale

The app runs on the host machine (usually Fabian's). Teammates open it in their browser.
Nothing is installed on their side.

**How it works.** Only the frontend dev server (port **5173**) listens on all network
interfaces. The browser calls the API with a relative path (`/api/...`), and the dev
server proxies it to the backend inside Docker. So the app works under any host name or
IP. The API (8000) and Postgres (5432) stay bound to `127.0.0.1` and are not reachable
from other machines. The backend accepts browser origins only from localhost, the LAN
subnet and Tailscale (`HENA_CORS_NETWORKS`, default includes `100.64.0.0/10`), and
rejects state-changing requests from any other `Origin`.

### On the host (once)

1. In `.env`, set your LAN subnet in `HENA_CORS_NETWORKS`, e.g.
   `127.0.0.0/8,::1/128,192.168.1.0/24,100.64.0.0/10`. Run `ipconfig`: an address
   `192.168.1.11` with mask `255.255.255.0` means `192.168.1.0/24`.
2. Open the firewall for 5173 on **private networks and Tailscale only** (never public).
   Run in an **Administrator** PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\windows\firewall-5173.ps1
   # If your home/office network shows as "Public", mark it Private at the same time:
   powershell -ExecutionPolicy Bypass -File scripts\windows\firewall-5173.ps1 -MakePrivate Ethernet
   ```
   Re-run it after installing Tailscale; the Tailscale rule needs the Tailscale adapter.
   `-Remove` deletes the rules.
3. `docker compose up --build -d`
4. Find your addresses: `ipconfig` (LAN, e.g. `192.168.1.11`) and `tailscale ip -4`
   (e.g. `100.101.102.103`).

### Teammates connect

| Where they are | Open |
|---|---|
| Same Wi-Fi / LAN | `http://<host LAN IP>:5173`, e.g. `http://192.168.1.11:5173` |
| Anywhere, via Tailscale | `http://<host Tailscale IP>:5173`, e.g. `http://100.101.102.103:5173` |

For Tailscale: install it, sign in, and accept the invitation to the host's tailnet (or
have the host share the machine with you). `tailscale status` should list the host.

Log in with the account the admin created for you under **Përdoruesit**.

**Using a MagicDNS name** (e.g. `http://hena-pc.tail1234.ts.net:5173`) instead of the IP:
add it to `.env` on the host and restart (`docker compose up -d`):
```
HENA_ALLOWED_HOSTS=hena-pc.tail1234.ts.net     # dev server accepts this Host header
HENA_CORS_HOSTS=localhost,.tail1234.ts.net      # API accepts this Origin
```
The dev server answers only to IPs, `localhost` and listed names (DNS-rebinding protection).

**Troubleshooting.** Page doesn't load from another machine: check the network is
*Private* (`Get-NetConnectionProfile`), the firewall rules exist
(`Get-NetFirewallRule -Group "Hena dev server"`), and `docker compose ps` shows
`0.0.0.0:5173->5173`. "Blocked request. This host is not allowed": add the name to
`HENA_ALLOWED_HOSTS`. "Kërkesë e pavlefshme" on login: the browser's network is not in
`HENA_CORS_NETWORKS`.

This is a development setup over plain HTTP, meant for the team's private networks.
Don't publish port 5173 to the internet, and don't use Tailscale Funnel for it.

## 3. Run without Docker

Requirements: Python 3.12, Node 24, PostgreSQL 16.

```sh
# backend
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
cd backend
export DATABASE_URL=postgresql+psycopg://hena:<password>@localhost:5432/hena
export HENA_SECRET_KEY=<long random string> HENA_ADMIN_USERNAME=admin HENA_ADMIN_PASSWORD=<initial password>
alembic upgrade head
uvicorn app.main:app --reload

# frontend (another terminal)
cd frontend && npm install && npm run dev            # proxies /api to localhost:8000
```

## 4. Tests and linting

```sh
cd backend  && ruff check . && ruff format --check . && pytest   # SQLite by default, Postgres via DATABASE_URL
cd frontend && npm run lint && npm run typecheck && npm test
python scripts/scan_secrets.py --all && pytest scripts/tests
```

## Status

| Phase | Scope | Status |
|---|---|---|
| 1 | Skeleton, schema, invite-only auth, admin page, CI | ✅ done |
| 2 | Real data pipeline (openprocurement.al, KPP OCDS, company data) | ⏳ next |
| 3 | AI layer (subsectors, red flags, unit prices, anomaly score, SHAP, graph) | — |
| 4 | Platform polish (filters, pages, Sandbox, exports, design) | — |
