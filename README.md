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
