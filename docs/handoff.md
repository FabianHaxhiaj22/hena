# Handoff: Phase 2 (real data pipeline)

> **Update 24.11.2026: change of direction.** The platform now runs **only on synthetic
> data**, calibrated to aggregate statistics of the real sources evaluated below (branch
> `feature/synthetic-data`, see [synthetic-data.md](synthetic-data.md)). No real tender data
> is loaded. The pipeline code stays in the repo unused. The Mendeley "open decisions" below
> are resolved as follows:
> - The dataset is used for aggregates only, with v2 cited.
> - The health definition is CPV 33 or health buyer.
> - Small Value procurements are kept in the statistics.
> - Sanction fields are not used.
>
> The rest of this file is the state before that decision.

*Written 24.11.2026 at the end of a session. Branch `feature/data-pipeline`, author Fabian.
Nothing is merged into `main` and no data has been loaded into the database.*

## Where Phase 2 stands

The planned source can't be scraped. `openprocurement.al` and `opencorporates.al` answer
every automated request, even `robots.txt`, with a Cloudflare bot challenge
(`cf-mitigated: challenge`, HTTP 403). We don't bypass it. The team decided not to contact
the operators.

What we found instead:

| Source | Status | Notes |
|---|---|---|
| **KPP appeals**: Open Contracting registry, publication 134 (CC BY 4.0) | ✅ Open, downloaded, analysed | 3,293 appeals 2020–2025; ~430–500 with a health-sector buyer (depending on the name rule). Has tender reference `REF-…`, buyer, title, estimated value, complainant NIPT, decision code. `upheld` is only explicit for VD-P/VD; final decisions (VP) → null. |
| **Mendeley "Public Procurement, Companies, and Contracting Networks"**, DOI 10.17632/nfhtfwn5nk.2 (CC BY-NC-SA 4.0) | ✅ Albania files downloaded, evaluated, **awaiting decisions** | Official APP data 2010–2025, ≈46,800 health tenders. No titles, no reference numbers, winners only, no PDFs. Bidder names contain natural persons. See [data-source-mendeley.md](data-source-mendeley.md). |
| GTI Global Public Procurement Dataset (Mendeley fwzpywbhgw / w9mzf4vswh) | ❌ No Albania | 42 country files, no `AL`. |
| Official APP portal (app.gov.al) | ⚠️ Possible later | No Cloudflare/captcha. Winner-notice and register searches are POST forms that `robots.txt` doesn't block; document downloads and exports are disallowed. Not submitted yet; needs its own crawler and a decision. |
| openprocurement.al by hand (normal browser) | ⏸ Planned, not started | Team saves pages + "Convert into json" by hand. Its role depends on the Mendeley decision (gap-filler instead of main source). |

## Open decisions (Mendeley dataset)

1. **Adopt it as the primary tender source?** (recommended)
2. **Health definition:** CPV starting with 33 *or* a health-institution buyer (proposed),
   after reviewing the 533 matched buyer names.
3. **Small Value procurements** (66% of health rows): keep or drop?
4. **Sanction fields** (judicial/debarment records): drop (recommended), or a company-level
   flag for legal entities only.
5. **Cite version 2 or 1** of the DOI (v2 was evaluated).
6. Role of **manual collection**: gap-filler for titles, reference numbers and criteria PDFs
   on a sample (recommended), or a full 300-tender sample.
7. **APP portal crawler** (winner notices: winner, NIPT, value, reference): build it or not.

Fixed regardless of the decisions: `bidder_name` is never loaded (companies by NIPT only),
and Mendeley values are stored as `real` with `source_url = https://doi.org/10.17632/nfhtfwn5nk.2`.

## What is committed vs. not

All on `feature/data-pipeline` (pushed to GitHub, no pull request yet, not merged):

| Commit | Content | State |
|---|---|---|
| `ci: retry frontend checks …` | `--retry` for the flaky compose smoke test | Done |
| `backend: schema fields … (migration 0002)` | `tenders.source`, announcement/winner-notice PDF links, `reference_number` index; `appeals.complaint_number`, `decision_type`. Upgrade/downgrade tested, `alembic check` clean | Done; **not applied** to the local Docker DB |
| `pipeline: work in progress …` | `hena_pipeline`: polite fetcher (`http.py`), raw cache (`store.py`), cleaning (`clean.py`), health rule (`health.py`), upserts (`entities.py`), KPP loader, manual-file loader (provisional mapping), report generator; `docs/data-source-mendeley.md` | **WIP**: lint-clean and importable, but no tests and never run against a database |
| `docs: handoff …` | this file | Done |

**Not committed (by design, gitignored):**
- `.env` (secrets)
- `data/raw/mendeley_nfhtfwn5nk/` (the two Albania files, 26 MB, SHA-256 verified). It contains bidder names, some of them natural persons, so keep it local.

**Outside the repo:** exploration downloads (KPP file, page probes) and the pre-rewrite
history backup (`hena-before-rewrite.bundle`, no secrets) are in the session scratchpad.
They may be cleared by the system.

**Not done yet:**
- KPP load into the database
- `docs/data-quality-300.md`
- manual-collection checklist and folder guide
- pipeline tests
- `pipeline` Docker service
- `httpx` in `pipeline/requirements.txt`
- CI pipeline job installing the backend requirements

## Exact next steps

1. **Review [data-source-mendeley.md](data-source-mendeley.md)** and answer the open
   decisions above.
2. On the branch: `git switch feature/data-pipeline && git pull`, then
   `scripts/set-author <who is working>`.
3. **Finish the pipeline foundation (before loading anything):**
   1. Add `httpx==0.28.1` to `pipeline/requirements.txt`.
   2. In CI, make the pipeline job install `backend/requirements.txt` and set
      `PYTHONPATH=backend:pipeline`.
   3. Write tests (`pipeline/tests/`): `clean.py`, `http.py` (with `httpx.MockTransport`:
      robots, rate limit, cache hit, challenge stops), the KPP loader with a small
      *fictional* fixture, the manual loader with a fictional folder, and the report.
   4. Add a CLI (`python -m hena_pipeline kpp | mendeley | manual | inspect | report`).
   5. Add a `pipeline` compose service (profile `tools`, mounts `./data`, `./docs`) so it
      runs in Docker. Postgres drivers don't load on the Windows host.
4. **If Mendeley is adopted:** write `loaders/mendeley.py`:
   - health filter per decision 2–3
   - no `bidder_name` and no sanction fields
   - winner by NIPT, `num_bidders = lot_bidscount`, `winning_bid = bid_price` (verify the
     currency on 3–5 APP notices first)
   - `ceiling_value` null
   - edgelist → later graph work

   Add tests.
5. Rebuild and migrate: `docker compose up --build -d` (backend runs `alembic upgrade head`
   → 0002).
6. Load: KPP first, then Mendeley (`docker compose run --rm pipeline kpp`, …).
7. Generate `docs/data-quality-300.md` (`python -m hena_pipeline report`). Rename it if the
   sample isn't 300 tenders.
8. Open the PR `feature/data-pipeline → main`, wait for green CI, review, merge
   (fast-forward, as for PR #1/#2).
9. Only after review: decide the manual-collection checklist (per person, ~100 each or
   fewer as gap-filler) and whether to build the APP portal crawler.

## Security audit (24.11.2026)

The audit only reported findings; nothing risky was changed.

| Check | Result |
|---|---|
| Secrets/keys/passwords/emails/.env in **all history, all branches** (6 refs, 13 commits, 123 file versions, repo scanner rules) | **0 findings** |
| Keyword sweep (password/secret/token/api key/private key) over all history, reviewed by hand | Only placeholders (`change-me…`, `<…>`, `${…}`), env references, test fixtures and the throwaway CI-only DB password/secret key in `ci.yml` |
| Commit identities and messages, all refs | All author/committer = Fabian's GitHub noreply; no other emails |
| Risky paths ever committed (`.env`, `data/`, caches, DBs, keys, `settings.local.json`) | **None** |
| `.env`, `data/raw/`, `data/manual/`, `.venv`, `node_modules`, `dist`, caches, `*.db`, `settings.local.json` ignored | ✅ All ignored; no ignored file is tracked; no stray untracked files |
| `npm audit` (frontend, 290 packages) | **0 vulnerabilities** |
| `pip-audit` (backend runtime + dev requirements, includes httpx) | **No known vulnerabilities** |

**Findings to act on (none fixed):**

1. **Pre-rewrite commits are still served by GitHub** by direct SHA (e.g. `0e9474d`). They
   contain no secrets, only the removed AI co-author trailer. GitHub Support can purge them.
2. **GitHub secret scanning is disabled** on the repo. Enable it (and push protection) if
   the plan allows. The local hooks and CI scanner cover this meanwhile.
3. **Default DB credential fallback:** `backend/app/config.py` and `backend/alembic/env.py`
   default `DATABASE_URL` to `postgresql+psycopg://hena:hena@localhost:5432/hena`. Low risk
   (local dev only), but a deployment that forgets `DATABASE_URL` would try a weak
   credential. Consider making it required outside tests.
4. **First admin password** was shown once in the chat session that set up `.env`. If it
   hasn't been changed at first login yet, log in and change it now.
5. **Personal data on disk:** `data/raw/` (Mendeley bidder names, KPP complainant names) is
   local only. Don't copy it to shared drives. Delete it at the end of the project.
6. **Docker Desktop's Windows Firewall rule** allows all ports on Public networks. Port 5173
   is protected by our block rule, but other published ports wouldn't be. Review it.
7. **Not covered:** Docker base images (`python:3.12-slim`, `node:24-alpine`,
   `nginx:1.27-alpine`, `postgres:16-alpine`) weren't scanned for CVEs (e.g. `docker scout`).
8. Merged branches `fabian/set-author` and `fabian/team-access` still exist on GitHub.
   Harmless; delete when convenient.
