# Development setup

*Moved from the README. For the Docker quick start see the
[README](../README.md#run-it-with-docker); for branches, reviews and commit authorship see
[CONTRIBUTING.md](../CONTRIBUTING.md).*

## Privacy setup (once per clone)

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
   [CONTRIBUTING.md → Authorship](../CONTRIBUTING.md#authorship-who-did-the-work-is-the-author).

The hooks in [.githooks/](../.githooks/) then:

* **prepare-commit-msg** – adds `Co-authored-by:` trailers for every team member who
  is not the commit's author (no duplicates), so every commit credits all three of us.
* **pre-commit** – refuses a non-noreply author or committer and scans the staged changes for
  email addresses, API keys, tokens, private keys, hard-coded passwords and `.env` files.
* **pre-push** – scans all tracked files plus the author/committer/trailer emails of
  the commits being pushed; the push is aborted on any finding.

CI runs the same scanner ([scripts/scan_secrets.py](../scripts/scan_secrets.py)) on every push.

Secrets live only in `.env` (gitignored). Copy [.env.example](../.env.example) and fill it in.

## Run without Docker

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

## Tests and linting

```sh
cd backend  && ruff check . && ruff format --check . && pytest   # SQLite by default, Postgres via DATABASE_URL
cd frontend && npm run lint && npm run typecheck && npm test
python scripts/scan_secrets.py --all && pytest scripts/tests
python -m pytest synthetic/tests     # calibration fit, no real names, answer-key isolation
```
