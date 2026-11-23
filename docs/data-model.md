# Data model and provenance

Source of truth: [backend/app/models.py](../backend/app/models.py) and the Alembic
migrations in [backend/alembic/versions/](../backend/alembic/versions/).

## Provenance: where each kind of value lives

The separation is **structural**: real, derived and simulated values live in different
tables, so a query that reads real tables can never pick up a simulated value by accident.

| Origin | Tables | Provenance stored |
|---|---|---|
| `real` | `tenders`, `bids`, `institutions`, `companies`, `appeals`, `company_owner_links` | `source_url` + `raw_document_id` → `raw_documents` (cached raw HTTP response, SHA-256, fetch time) |
| `derived` | `derived_values`, `red_flags`, `risk_scores`, `subsector_labels` (rule/model) | `method`, `model_version`, `evidence_url`, `evidence_page`, `evidence_text` |
| `simulated` | `sandbox_values` only | `generator`, `seed`. Rendered only next to `sandbox_aliases` |

* **Cleaning is not altering.** Albanian number/date formats are parsed into numeric/date
  columns. The original text stays in the cached raw response. Missing values stay `NULL`;
  they are never imputed into real tables.
* **Datasets.** Core tables have `dataset ∈ {real, demo}`. `demo` holds fictional entities
  with planted anomalies, used by tests. The Demo dataset is never mixed into real views.
* **Sandbox.** It shows real tenders, but every institution and company is replaced by
  its `sandbox_aliases.alias` ("Spitali A", "Kompania B"). Simulated values (such as unit
  prices where none are public) come from `sandbox_values`. The API layer refuses to
  serialize a simulated value together with a real entity name, and a test enforces this
  from Phase 4.

## People are never stored

* `users` has no email or phone column. Usernames that look like emails are rejected.
* Company owners and administrators are reduced to `company_owner_links.owner_key`, an
  HMAC of the normalized name computed with `HENA_OWNER_HASH_KEY`. Two companies with the
  same key share an owner. The UI shows this only as **"pronar i përbashkët"**.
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
| `red_flags` | Per-tender flag results with observed value, threshold, evidence |
| `risk_scores` | 0–100 score within subsector, rule and anomaly components, SHAP reasons |
| `sandbox_aliases`, `sandbox_values` | Sandbox-only anonymized names and simulated values |

## Subsectors

Imazheria · Laboratori · Pediatria · Onkologjia · Kardiologjia · Anestezi dhe reanimacion ·
Kirurgjia dhe sallat e operacionit · Ilaçet e përgjithshme · Tjetër
