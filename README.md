# Hëna

[![CI](https://github.com/FabianHaxhiaj22/hena/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/FabianHaxhiaj22/hena/actions/workflows/ci.yml)
[![Code: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Data: CC BY-NC-SA 4.0](https://img.shields.io/badge/data-CC%20BY--NC--SA%204.0-lightgrey.svg)](LICENSE-DATA.md)

**Risk signals for public health procurement in Albania.** Hëna ranks health-sector
tenders by red flags and explains every score in plain Albanian, so an auditor or a
journalist knows which tenders to read first. Typical red flags are a single bidder, a
winning bid at 98 % of the ceiling, a one-day deadline, the same supplier winning again
and again, and companies taking turns.

> [!IMPORTANT]
> **All data in Hëna is synthetic.** Every hospital, company, tax number (NIPT), tender
> and owner is fictional. The data comes from a generator calibrated to aggregate
> statistics of real Albanian health procurement, and tests fail if a real name appears.
> **A risk signal is not proof of corruption.** The app says *tregues rreziku* (risk
> indicator), never "fraud". [More below](#synthetic-data-only).

Hëna is a three-person university project for an AI course. It was built in four phases,
every change reviewed in a pull request, with a blind benchmark for every risk model.

![Home page: the five tenders to read first](docs/images/app/01-home.png)

| | |
|---|---|
| ![A high-risk tender told as a story: the verdict, the reasons ranked by weight, the evidence, the criteria document read by rules and by the LLM, and "Ma shpjego"](docs/images/app/03-tender.png) | ![Company network: 13 communities, possible bid rotation (red ring) and shared owners (dashed)](docs/images/app/04-network.png) ![Eksploro modelin: the top 50 under a what-if setting against the frozen model](docs/images/app/05-eksploro.png) |

<details>
<summary>More screenshots</summary>

| Tender search | Methodology: v1, v2, v3 on the blind test |
|---|---|
| ![Tender search filtered to high risk](docs/images/app/02-tenders.png) | ![Methodology page, benchmark charts](docs/images/app/06-methodology.png) |
| **Rreth nesh (about)** | **Company profile, dark mode** |
| ![About page with the project in figures](docs/images/app/07-about.png) | ![Company profile in dark mode](docs/images/app/08-company-dark.png) |
| **Phone** | **Grafana during a load test** |
| ![Tender page on a phone](docs/images/app/09-phone-tender.png) | ![Grafana golden-signals dashboard](docs/images/monitoring/02-during-load.png) |

</details>

## Features

- **Tender search.** Full-text search and filters (risk level, subsector, red flag, buyer,
  winner, value, dates), all kept in the URL. Sorting, pages, and a CSV export that carries
  the data licence. The list is ranked by risk model v3, with a switch back to v2.
- **The tender page as a story.** The verdict comes first, then the reasons ranked by how
  much each adds, the evidence behind every indicator, the network signals and the bids.
  After those come the criteria document as the rules and the LLM read it, and the facts.
- **"Ma shpjego"** ("explain it to me"). A short plain-language summary written by an LLM
  from the tender's stored facts only. A guard rejects any number or name that is not in
  those facts, and the disclaimer is added by code.
- **PDF dossier.** *Shkarko dosjen* builds the tender's whole story as a PDF on the
  server, with embedded fonts, page numbers and the "risk signal, not proof" footer on
  every page. It never contains analyst labels or notes.
- **Network analysis.** Who wins from whom: communities, supplier concentration (HHI),
  possible bid rotation and companies with a shared owner. Zoom, pan, search and full
  screen.
- **Institution trends** (*Si ka ndryshuar*). Per year: tenders, single-bid share,
  average risk and the top supplier's share. A year is marked when it jumps clearly above
  the institution's own earlier years. The leaderboard has a sparkline per institution
  and can show only the ones with a recent jump.
- **Analyst feedback with active learning.** Analysts label tenders (confirmed
  suspicious, false alarm, unclear) with a short note. The *Vlerësimet* page compares the
  labels with the model and measures agreement between analysts (Cohen's kappa). It also
  suggests what to review next: tenders near the "i lartë" line, where a label resolves
  the most doubt. Labels never change the frozen scores.
- **What-if exploration** (*Eksploro modelin*). Sliders for every indicator's weight and
  threshold, the corroboration factor, the overall/subsector balance and the Isolation
  Forest weight, plus presets. It answers live which tenders enter or leave the top 50
  and how far each moves. It recomputes from stored values without retraining, the frozen
  settings reproduce every stored score exactly, and nothing is saved.
- **Monitoring.** Prometheus, a provisioned Grafana dashboard for the four golden
  signals, synthetic checks from outside and alert rules on symptoms
  ([below](#monitoring)).
- **Accounts.** Invite-only, three roles (admin, analyst, viewer), and a forced password
  change at first login. Albanian UI, light and dark mode, works on phones.

## Architecture

```mermaid
flowchart LR
  user([Browser<br/>React + TypeScript, Albanian UI])

  subgraph stack[Docker Compose]
    fe[frontend<br/>Vite dev server :5173<br/>or nginx in production]
    api[API<br/>FastAPI :8000]
    db[(PostgreSQL 16)]

    subgraph ml[Batch jobs in the backend image: results stored, versioned]
      risk[Risk models v1, v2, v3<br/>red flags, Isolation Forest, SHAP]
      net[Company graph<br/>NetworkX: Louvain, HHI,<br/>rotation graph 1.2 / 1.3, shared owners]
      clf[Subsector classifier<br/>TF-IDF + logistic regression]
      docs[Document analysis<br/>LLM or regex rules]
    end

    subgraph mon[Monitoring]
      prom[Prometheus<br/>+ alert rules]
      graf[Grafana]
      pgx[postgres-exporter]
      bb[blackbox-exporter]
    end
  end

  llm[(Gemini API<br/>optional)]
  gen[synthetic/<br/>calibrated generator] -->|dataset JSON| db
  bench[benchmark/<br/>freeze, then one blind evaluation] -.->|reads the answer key<br/>and frozen exports only| gen

  user -->|"/api/* (same origin)"| fe --> api --> db
  ml -->|write scores, flags, signals| db
  api -->|"Ma shpjego"| llm
  docs -.-> llm
  prom -->|"internal :9464/metrics"| api
  prom --> pgx --> db
  prom --> bb -->|probes like a user| fe
  graf --> prom
```

The batch jobs (`python -m app.risk.run`, `app.graph.run`, `app.classifier.run`,
`app.documents.run`) compute scores and signals and store them in Postgres, each row
tagged with its model version. The API only reads them, so pages are fast and every
number on screen traces back to a frozen version. Without an API key, document analysis
falls back to rules and "Ma shpjego" to a fixed template.

## AI and ML methods

| Component | Method | Why |
|---|---|---|
| **Red flags** | Rule-based indicators from the procurement-integrity literature: single bidder, bid ≥ 98 % of the ceiling, short deadline, non-open procedure, split purchases, repeat winner, upheld appeals. Every flag stores its observed value and threshold | Transparent: each one can be checked by hand |
| **Isolation Forest + SHAP** | An Isolation Forest per subsector and procedure finds unusual tenders without labels. **SHAP** (TreeExplainer) splits its output into one contribution per feature, so every score's reasons add up exactly | No labelled corruption cases exist to train on |
| **Risk model v1** | 7 flags + the forest at 40 %, percentile within the subsector | The baseline, frozen and benchmarked first |
| **Risk model v2** | 11 graded indicators combined as independent evidence (**noisy-OR**): a graded repeat winner, "upheld appeal, same winner", and three network signals. The forest drops to 10 % | Fixes v1's weak spots found in its benchmark |
| **Risk model v3** (the app's model) | v2's indicators, with bid rotation tested by graph 1.3. Indicators are grouped into **families of evidence**, and every family after the strongest counts double (**corroboration**). The score blends the **overall rank with the subsector rank** | Fixes v2's weak spots: rotation not found, accuracy lost to the subsector rank, a weaker top of the list |
| **Graph 1.3 rotation** | A small group (2–3 companies) taking turns at one buyer more regularly than chance. An **exact permutation test** on the order of wins, cover bids as supporting evidence (**Fisher's method**), and **Bonferroni** over the groups tested, at 1 % per buyer market | Collusion is a pattern between companies, invisible tender by tender |
| **Subsector classifier** | **TF-IDF** (word 1–2-grams + character 2–5-grams) + **logistic regression**, tested against the keyword rules on held-out title templates | To test whether ML beats keywords on unseen phrasings. It didn't, so the app keeps the rules |
| **Document analysis** | **Gemini** (`gemini-3.1-flash-lite`, JSON output) extracts quantity, unit and tailored requirements ("brand X only") from criteria documents. When there is no key or a call fails, **regex rules** take over | Unit prices and tailored specifications are classic red flags |
| **"Ma shpjego"** | Facts from the database → fixed template → optional LLM rewrite, rejected if it adds any number or capitalised name not in the facts | Plain language without hallucinated facts |

Explainers for each part: [docs/README.md](docs/README.md).

## Results (honest version)

Every risk model was **frozen before its test set existed**. Anomalies are planted in the
synthetic data at positions chosen by a secret seed. The answer key lives in a separate
file that only [`benchmark/`](benchmark/) reads, after a hash check proves the scores were
frozen first. The git history shows the order: freeze, then generate the test set with a
new secret seed, then evaluate once.

**Blind test set v4**: 4,391 tenders in the headline, 243 of them planted anomalies
(5.5 %, so random ranking gives 5.5 % precision). v3 was frozen first, then v4 was
generated, then v1, v2 and v3 were each evaluated once
([full report](docs/benchmark/risk-model-v3-evaluation-v4.md)).

| Metric | v1 | v2 | v3 (app) |
|---|---:|---:|---:|
| AUC | 0.791 | 0.873 | **0.914** |
| Precision@50 | 66 % | 64 % | **82 %** |
| Precision@200 | 34 % | 39 % | **57 %** |
| Recall in the top 10 % | 44 % | 47 % | **64 %** |

v3's largest gains are on split purchases (top-10 % recall 32 % → 51 % → 87 %) and repeat
winners (30 % → 35 % → 51 %). v1 and v2 still reproduce their frozen outputs exactly.

**Limitations, said first:**

- **Bid rotation is still mostly missed.** On v4, graph 1.3 fired on 6 tenders, and all 6
  were planted rotations. But it found only 6 of the 26 planted rotation tenders (top-10 %
  recall 27 %, type AUC 0.66). v2's test fired on 103 tenders and caught none. The test is
  strict by design and was not loosened.
- **The single-bid trade-off.** v3 ranks rigged single bids lower than v1 did (top-10 %
  recall: v1 100 %, v2 92 %, v3 87 %; AUC 0.99 → 0.96). Their evidence lies in one
  family, and v3 lets a second family count double. That is the price of corroboration:
  one very strong kind of evidence against two moderate ones.
- **Synthetic-benchmark limits.** These numbers measure how well the models find *the
  anomalies we planted*, in data from *our own* generator. The positions were blind, but
  the seven anomaly types were known to the people who chose the indicators. Weights are
  reasoned, not learned, because no labelled real cases exist. Real procurement fraud is
  rarer, more varied and unlabelled. Read the results as evidence that the pipeline works
  end to end, not as a detection rate on real tenders.
- **The disclosed pre-freeze check.** The three v3 changes were chosen *because* of v2's
  public per-type results on the v3 test set (aggregates, no answer key). Graph 1.3's
  definition was corrected twice on a public-seed development set, with its output in
  view but no labels. Before the freeze, its count on the app's v3 data (11 tenders,
  against 479 for graph 1.2) was looked at, and nothing was changed because of it. So the
  gains on the targeted types are the least surprising part. v4's key is now spent: any
  change needs a v5 test set.

**Other results:**

- **The Isolation Forest alone is close to random** (AUC 0.57 on v4, 0.56 in the first
  benchmark). In v1, mixing it in at 40 % lowered the ranking, which is why v2 and v3
  keep it at 10 %.
- **The ML classifier lost to the keyword rules** on held-out title templates: 50.8 % vs
  67.0 % accuracy. On the training templates it scored 99.9 %, because it had memorised
  the generator's phrasings ([report](docs/benchmark/subsector-classifier.md)).
- **Document extraction:** the LLM found tailored requirements with 100 % precision and
  98.8 % recall, the regex rules with 61.9 % and 75.0 %. On phrasings the rules were not
  written for, they got 68.7 % of quantities right, the LLM 99.4 %
  ([report](docs/benchmark/document-extraction-v3.1.md)).

Every report, including v1's first benchmark and the v1/v2 evaluation on v3:
[docs/README.md](docs/README.md#benchmark-reports).

## Run it with Docker

Requirements: Docker with Compose, and Python 3.12 for the data generator.

```sh
git clone https://github.com/FabianHaxhiaj22/hena.git && cd hena
cp .env.example .env
```

Fill in `.env`: the database password, `HENA_SECRET_KEY`, the first admin's password, the
secret seeds and `GRAFANA_ADMIN_PASSWORD`. Generate each with
`python -c "import secrets; print(secrets.token_hex(32))"`. The backend refuses to start
while a `change-me` placeholder is left. Avoid `$` in values, because Compose expands it.

```sh
docker compose up -d --build
```

Generate the synthetic data and run the models. Your seeds are your own secrets from
`.env`:

```sh
HENA_SYNTH_SEED=<your HENA_SYNTH_SEED_V3> python -m synthetic.generate \n  --out data/synthetic/dataset_v3.json --answer-key data/benchmark/answer_key_v3.json
docker compose exec backend python -m app.synthetic_load /data/synthetic/dataset_v3.json
docker compose exec backend python -m app.graph.run              # company graph
docker compose exec backend python -m app.risk.run               # risk model v2
docker compose exec backend python -m app.risk.run --model v3    # v3, the app's model, stored next to v2
python -m synthetic.titles --out data/synthetic/title_corpus.json
docker compose exec backend python -m app.classifier.run         # subsector classifier
HENA_DOCS_SEED=<your HENA_DOCS_SEED> python -m synthetic.documents
docker compose exec backend python -m app.documents.run load /data/synthetic/documents_v3.1.json
docker compose exec backend python -m app.documents.run analyze  # LLM if GEMINI_API_KEY is set, else rules
```

| | |
|---|---|
| App | <http://localhost:5173>. Log in with `HENA_ADMIN_USERNAME` / `HENA_ADMIN_PASSWORD`. You must change the password at first login; then create accounts under *Përdoruesit* |
| Grafana | <http://127.0.0.1:3000> (`GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD`) |
| Prometheus | <http://127.0.0.1:9090> |

The LLM is optional. Without `GEMINI_API_KEY`, document analysis uses the rules and
"Ma shpjego" uses the template.

Teammates can open the app over the LAN or Tailscale at `http://<lan-ip>:5173` or
`http://<tailscale-ip>:5173`. Only port 5173 listens on all interfaces; everything else is
bound to `127.0.0.1`. Setup, firewall script and troubleshooting:
[docs/team-access.md](docs/team-access.md). Development without Docker, git hooks, tests
and linting: [docs/development.md](docs/development.md).

## Monitoring

The stack includes **Prometheus**, **Grafana**, **postgres-exporter** and a **blackbox
exporter** that probes the app from outside, the way a user would. The API records request
counts, latency histograms, status codes and in-flight requests per route. It serves them
on an internal port that is never published.

The provisioned Grafana dashboard covers the four golden signals (latency p50/p95/p99,
traffic, 4xx/5xx errors, saturation), plus database connections, uptime per service and
probe results. Alert rules watch **symptoms**: failing probes, a 5xx rate above 5 %, p95
above 1 s, and scrape targets that are down.

```sh
python scripts/loadtest.py                    # steady traffic, so the dashboard moves
python scripts/loadtest.py --mode spike
python scripts/loadtest.py --mode db-outage   # stops Postgres on purpose; alerts fire, then it recovers
```

Explainer (architecture, RED/USE, SLIs and SLOs, PromQL, the outage experiment):
[docs/explainers/monitoring.md](docs/explainers/monitoring.md).

## Security

- **Secrets** live only in `.env` (gitignored). A custom scanner in the pre-commit and
  pre-push hooks and in CI blocks keys, tokens, passwords, personal emails and `.env`
  files. Before the repository was made public, the full history of every branch and
  pull request was scanned with gitleaks and for the actual secret values.
- **Fail-safe configuration.** The backend refuses to start without `DATABASE_URL` or
  with a missing, placeholder or weak `HENA_SECRET_KEY`. It never names the rejected
  value in its logs.
- **Accounts.** Argon2 password hashes and invite-only accounts with one-time passwords.
  The first admin must change its password before anything else works. Failed logins are
  throttled per account (5 in 5 minutes) and per client address (20 in 5 minutes).
- **Sessions and CSRF.** HttpOnly, `SameSite=Strict` cookie. State-changing requests need
  a custom header and an allowed `Origin`.
- **Network.** Only the frontend listens beyond localhost. The API, Postgres, Prometheus
  and Grafana bind to `127.0.0.1`, and the metrics port is not published at all.
- **Data.** Synthetic only. Answer keys and seeds never enter the repository or the
  backend container.

This is a development stack over plain HTTP, not hardened for the public internet.
Report vulnerabilities privately: [SECURITY.md](SECURITY.md).

## Tech stack

| Layer | |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, Vitest |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, Argon2, PyJWT, ReportLab |
| Data and ML | pandas, NumPy, scikit-learn (Isolation Forest, TF-IDF, logistic regression), SHAP, NetworkX |
| LLM | Google Gemini (`gemini-3.1-flash-lite`) through a provider-neutral client; optional |
| Database | PostgreSQL 16 |
| Monitoring | Prometheus, Grafana, postgres-exporter, blackbox-exporter, prometheus-client |
| Tooling | Docker Compose, GitHub Actions (privacy scan, lint, tests, reversible migrations, compose smoke test), ruff, ESLint |

## Synthetic data only

**Every hospital, institution, company, NIPT, tender, appeal and owner in Hëna is
fictional.** The data comes from a generator calibrated to **aggregate statistics** of
real Albanian health procurement 2013–2025: single-bid share, procedure mix, value and
deadline distributions, appeal rates. No real record is copied, loaded or committed.
Tests fail if a real institution, place or company name, or a real NIPT, appears in the
data or the UI, and the app's footer says the data is synthetic. Method:
[docs/synthetic-data.md](docs/synthetic-data.md).

Statistics source: Veljanov & Fazekas (2026), *Public Procurement, Companies, and
Contracting Networks*, Mendeley Data,
[doi:10.17632/nfhtfwn5nk.2](https://doi.org/10.17632/nfhtfwn5nk.2), CC BY-NC-SA 4.0. KPP
complaints come from the Open Contracting Data Registry, CC BY 4.0. The files derived
from them are listed in [LICENSE-DATA.md](LICENSE-DATA.md).

## Team

| Member | GitHub | Role |
|---|---|---|
| Fabian Haxhiaj | [@FabianHaxhiaj22](https://github.com/FabianHaxhiaj22) | Data pipeline and calibration, company graph and rotation analysis, monitoring, institution trends, repository owner |
| Avni Zeneli | [@Duke-sketch](https://github.com/Duke-sketch) | Risk models v1–v3 and their blind benchmarks, analyst feedback, what-if exploration |
| Arbi Varvarica | [@A4bi](https://github.com/A4bi) | LLM layer (document analysis, "Ma shpjego"), API and frontend, PDF dossier |

Every pull request was reviewed by the team. How we work (branches, reviews, commit
authorship): [CONTRIBUTING.md](CONTRIBUTING.md).

## Built with AI assistance

Hëna was built with the help of AI tools. Claude Code helped write and review code, tests
and documentation, and Gemini runs inside the app for document analysis and
"Ma shpjego". The team chose the scope, the methods and the design, and reviewed the work
in a pull request after every phase. The benchmark protocol (freeze first, then a new
secret test set, then one evaluation) exists so that no one, human or AI, can tune a
model to its test.

## Repository layout

```
backend/     FastAPI app, migrations, risk models, graph, classifier, LLM, dossier, metrics
frontend/    React app (Albanian UI)
synthetic/   Calibrated data generator, titles, documents, real-name blocklist
benchmark/   Freeze, reproduction check and blind evaluation (the only code that reads answer keys)
pipeline/    Real-data pipeline used to compute the calibration aggregates (kept, unused by the app)
monitoring/  Prometheus, alert rules, blackbox and Grafana provisioning, dashboard
scripts/     Secret scanner, author switcher, load test, Windows firewall helper
docs/        Explainers, benchmark reports, data model, data sources (index: docs/README.md)
```

## License

Code: [MIT](LICENSE). Data derived from the Mendeley dataset:
[CC BY-NC-SA 4.0](LICENSE-DATA.md). Security issues: [SECURITY.md](SECURITY.md).
