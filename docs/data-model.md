# Data model and provenance

Source of truth: [backend/app/models.py](../backend/app/models.py) and the Alembic
migrations in [backend/alembic/versions/](../backend/alembic/versions/).

## Which data the app uses

**The app runs only on synthetic data** ([synthetic-data.md](synthetic-data.md)). All rows
it shows have `dataset = demo` (fictional) and `tenders.source = 'synthetic'`. They are
loaded by `backend/app/synthetic_load.py`, and the dashboard counts only these rows. The app
shows one footer notice instead of per-value badges, and there is no Sandbox mode.

The schema still supports real data. The Phase 2 pipeline (`pipeline/`) is kept in the
repo, unused, and would write `dataset = real` rows with `source_url` + `raw_document_id`
(cached raw response), derived values with evidence in `derived_values`, and
`tenders.source` = `openprocurement` / `kpp`. The earlier Sandbox tables were dropped
in migration 0003.

## People are never stored

* `users` has no email or phone column. Usernames that look like emails are rejected.
* Company owners and administrators are reduced to `company_owner_links.owner_key`, an
  HMAC of the normalized name computed with `HENA_OWNER_HASH_KEY`. Two companies with the
  same key share an owner. The UI shows this only as **"pronar i përbashkët"**.
* The synthetic v2 dataset fills `owner_key` with anonymous codes (`P-0047`); no name,
  real or invented, ever exists. The key is never shown in the app or returned by the API.
* A test ([backend/tests/test_schema.py](../backend/tests/test_schema.py)) fails if any
  column name suggests personal data (email, phone, address, person, official, …).

## Tables (Phase 1)

| Table | Purpose |
|---|---|
| `users` | Invite-only accounts: `username`, `role` (admin/analyst/viewer), Argon2 `password_hash`, `must_change_password`, `token_version` (invalidates sessions) |
| `audit_events` | Account actions (created, reset, role change). Never contains passwords |
| `raw_documents` | Cache index of raw responses (source, URL, status, hash, path on disk) |
| `pipeline_runs` | Resumable pipeline runs (`cursor`, `stats`) |
| `institutions` | Contracting authorities (hospitals, ISKSH, ministries…) |
| `companies` | Economic operators, unique by (`dataset`, `nipt`) |
| `company_owner_links` | Hashed shared-owner links |
| `subsectors` | 9 fixed health subsectors (seeded by migration 0001) |
| `tenders` | One procurement procedure: ceiling (`fondi limit`), winner, winning bid, dates, procedure type, criteria document URL |
| `bids` | Bidder participation: company, bid value, rank, winner/disqualified |
| `appeals` | KPP appeals from OCDS, linked to tenders when matched; `upheld` |
| `subsector_labels` | Analyst ground truth, rule labels and model predictions |
| `derived_values` | Derived quantities and unit prices with evidence |
| `red_flags` | Per-tender result of each indicator of the risk model (7 for v1, 11 for v2 and v3): triggered, observed value, threshold, model version; for v2 and v3 also `evidence` (strength 0–1 and what it is based on) |
| `risk_scores` | 0–100 score (v1, v2: percentile within the subsector; v3: half the rank among all tenders, half within the subsector), rule and anomaly components, SHAP-based reasons ([explainer](explainers/risk-model.md)) |

## Network signals (Phase 3, migration 0004)

Written by `python -m app.graph.run` ([explainer](explainers/graph.md)). They are kept
apart from `red_flags` / `risk_scores`, which the graph never changes, and are meant as
inputs for risk model v2 (which recomputes them with the same code; it does not read these
tables). `model_version` is the graph version (`graph-1.2-…`).

| Table | Purpose |
|---|---|
| `network_runs` | One row per graph run: version, configuration, summary (communities, modularity, flagged pairs, `owner_links`) |
| `network_tender_signals` | Per tender: winner's and buyer's community, winner's share of the buyer's spending, buyer concentration (top-3 share, HHI), rotation flag, score, partner and evidence, `shared_owner_cobid` + `shared_owner_pairs` (sister companies bidding in it, migration 0005) |
| `network_company_signals` | Per company: community, number of buyers, wins, bids, value won, largest share held at one buyer, distinct co-bidders, rotation pairs, sister companies (`shared_owner_companies`) and tenders bid together with one (`shared_owner_cobids`, migration 0005), layout position |
| `network_institution_signals` | Per institution: community, tenders, spending, suppliers, top-1 / top-3 share, HHI, effective suppliers, rotation pairs, layout position |
| `network_rotation_pairs` | Every pair of companies that both won ≥ 2 tenders at one buyer in one subsector, with the rotation checks and `flagged`; graph 1.2 (migration 0006) adds `contested_bids`, `cover_bids` and `p_chance` |

`company_owner_links` was empty for the v1 synthetic data (no shared-owner edges; the
page said so). The v2 dataset fills it with anonymous owner codes, so the graph shows
sister companies and flags tenders where they bid against each other.

## Subsectors

Imazheria · Laboratori · Pediatria · Onkologjia · Kardiologjia · Anestezi dhe reanimacion ·
Kirurgjia dhe sallat e operacionit · Ilaçet e përgjithshme · Tjetër
