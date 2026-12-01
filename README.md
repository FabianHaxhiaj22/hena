# Hëna

**Tregues rreziku në prokurimet publike të shëndetësisë në Shqipëri.**

Hëna analyses public procurement tenders in Albania's health sector and ranks them by
risk signals (single bidder, bids close to the ceiling, short
deadlines, repeat winners, upheld KPP appeals, unit prices above the subsector
median, …). It is a university AI course project.

> **Rezultati tregon sinjale rreziku, jo provë korrupsioni.**
> The platform shows *risk indicators* ("tregues rreziku"), never accusations.

## Data: synthetic only

The platform runs **only on synthetic data**. All hospitals, institutions, companies,
NIPTs, tenders and appeals are fictional. They are generated from a model calibrated to
**aggregate statistics** of real Albanian health procurement (2013–2025): single-bid share,
Small Value share, procedure mix, value and deadline distributions, KPP appeal rates.
No real record is copied or loaded. The app shows one line in the footer,
*"Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve"*, and explains
the method and the source attribution on the **Metodologjia** page.

Anomalies are planted blindly for benchmarking: their positions depend on a secret seed, and
the answer key lives in a separate file the scoring code never reads. The current dataset
(v2) also gives every company anonymous owners (codes like `P-0047`, never names) and
plants a seventh anomaly, "fake competition" between companies with a shared owner. Tests make sure no real
institution, place or company name and no real NIPT appears in the data or the UI.
Details: [docs/synthetic-data.md](docs/synthetic-data.md).

Statistics source: Veljanov & Fazekas (2026), *Public Procurement, Companies, and Contracting
Networks*, Mendeley Data, [doi:10.17632/nfhtfwn5nk.2](https://doi.org/10.17632/nfhtfwn5nk.2),
CC BY-NC-SA 4.0; KPP complaints via the Open Contracting Data Registry (CC BY 4.0).

## Team

| Member | GitHub | Role |
|---|---|---|
| Fabian Haxhiaj | [@FabianHaxhiaj22](https://github.com/FabianHaxhiaj22) | Data pipeline, cloud, graph analysis (repo owner) |
| Avni Zeneli | [@Duke-sketch](https://github.com/Duke-sketch) | Risk model and validation |
| Arbi Varvarica | [@A4bi](https://github.com/A4bi) | LLM and platform |

Workflow, branches and reviews: [CONTRIBUTING.md](CONTRIBUTING.md).

## Repository layout

```
synthetic/  Synthetic data generator, titles, tender documents, calibration aggregates, real-name blocklist
pipeline/   Real-data pipeline (kept in the repo, unused) + calibration script
backend/    FastAPI API, SQLAlchemy models, Alembic migrations, risk model, graph, classifier, LLM
frontend/   React + Vite + TypeScript + Tailwind (Albanian UI)
docs/       Data model, methodology, reports
benchmark/  Freeze + blind evaluation scripts (the only readers of answer keys / truth)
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

Then generate and load the synthetic data (see [docs/synthetic-data.md](docs/synthetic-data.md)):

```sh
HENA_SYNTH_SEED=<HENA_SYNTH_SEED_V2 from .env> python -m synthetic.generate   # v2: dataset_v2.json + answer_key_v2.json
docker compose exec backend python -m app.synthetic_load /data/synthetic/dataset_v2.json
docker compose exec backend python -m app.graph.run     # company graph (network signals)
docker compose exec backend python -m app.risk.run      # risk model v2 scores (--model v1: the frozen v1)
```

Phase 3.3 (subsector classifier, tender documents, LLM analysis, "Ma shpjego"):

```sh
python -m synthetic.titles --out data/synthetic/title_corpus.json         # labelled title corpus (public seed)
HENA_DOCS_SEED=<from .env> python -m synthetic.documents                   # documents_v3.json + truth (kept apart)
docker compose exec backend python -m app.classifier.run                  # classifier: evaluate + label tenders
docker compose exec backend python -m app.documents.run load /data/synthetic/documents_v3.json
docker compose exec backend python -m app.documents.run analyze           # LLM if a key is set, else rules
```

The LLM is optional. Set `GEMINI_API_KEY` (or `HENA_LLM_PROVIDER` / `HENA_LLM_API_KEY` /
`HENA_LLM_MODEL`) in `.env`; without a key everything uses rule-based extraction and
template explanations. Details: [docs/explainers/classifier-llm.md](docs/explainers/classifier-llm.md).

Phase 4a (platform) needs no extra step: the pages read what the commands above stored.
Phase 4b adds one migration (`users.tour_seen_at`, applied on backend start): the
first-time walkthrough is remembered per user.
Pages: **Tenderët** (`/tenderet`, filters in the URL, CSV export), tender page, company
profile, **Institucionet**. Details: [docs/explainers/platform.md](docs/explainers/platform.md).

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
python -m pytest synthetic/tests     # calibration fit, no real names, answer-key isolation
```

## Status

| Phase | Scope | Status |
|---|---|---|
| 1 | Skeleton, schema, invite-only auth, admin page, CI | ✅ done |
| 2 | Data: synthetic dataset calibrated to real aggregates (real-data pipeline kept, unused) | ✅ done |
| 3 | AI layer: risk model (red flags, Isolation Forest, SHAP, blind benchmark: [explainer](docs/explainers/risk-model.md), [results](docs/benchmark/risk-model-benchmark.md), [blind replication on v2](docs/benchmark/risk-model-v1-replication-v2.md), [v2 on v3](docs/benchmark/risk-model-v2-evaluation-v3.md)); company graph (communities, concentration, bid rotation: [explainer](docs/explainers/graph.md)); subsector classifier, tender documents, LLM analysis and "Ma shpjego" ([explainer](docs/explainers/classifier-llm.md), [classifier](docs/benchmark/subsector-classifier.md), [documents](docs/benchmark/document-extraction-v3.md)) | ✅ done |
| 4a | Platform: tender search with filters and CSV export, tender page, company profile, institutions leaderboard and pages, links to the network, dashboard and methodology ([explainer](docs/explainers/platform.md)) | ⏳ in review |
| 4b | Visual design: editorial "Letër" style (newsprint light, ink dark, red only for risk), welcoming home page, tender page as a story, network zoom/fullscreen/legend, visual Metodologjia, first-time walkthrough, "Rreth nesh", "Ma shpjego" guard fix | ⏳ in review |
