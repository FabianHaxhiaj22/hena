# Hëna

[![CI](https://github.com/FabianHaxhiaj22/hena/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/FabianHaxhiaj22/hena/actions/workflows/ci.yml)
[![Code: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Data: CC BY-NC-SA 4.0](https://img.shields.io/badge/data-CC%20BY--NC--SA%204.0-lightgrey.svg)](LICENSE-DATA.md)

**Risk signals for public health procurement in Albania.** Hëna ranks health-sector
tenders by red flags (a single bidder, a winning bid at 99.8 % of the ceiling, a two-day
deadline, the same supplier winning again and again, companies taking turns) and explains
each score in plain Albanian, so an auditor or journalist knows which tenders to read
first.

> **A risk signal is not proof of corruption.** The app says *tregues rreziku* (risk
> indicator), never "fraud". All data is synthetic (see [below](#synthetic-data-only)).

A three-person university AI course project, built in four phases with a review after each.

![Home page](docs/images/app/01-home.png)

| | |
|---|---|
| ![A high-risk tender, told as a story: verdict, reasons, evidence, the document and "Ma shpjego"](docs/images/app/03-tender.png) | ![Company graph: communities, possible bid rotation (red rings), shared owners (dashed)](docs/images/app/05-network.png) ![Company profile, dark mode](docs/images/app/04-company-dark.png) |

<details>
<summary>More screenshots</summary>

| Tender search with filters | Methodology | Phone |
|---|---|---|
| ![Tenders](docs/images/app/02-tenders.png) | ![Methodology](docs/images/app/06-methodology.png) | ![Phone](docs/images/app/07-phone-tender.png) |

</details>

## Features

- **Tender search**: full-text search, filters (risk level, subsector, red flag, buyer,
  winner, value, dates) kept in the URL, sorting, CSV export with license attribution. A
  switch ranks the list with **risk model v3** (the app's model, default) or **v2** (the
  previous model); every other page shows v3
  ([explainer](docs/explainers/risk-model.md#v3-in-the-app)).
- **Tender page as a story**: verdict, the reasons ranked by how much each one adds,
  the evidence behind every flag, the bids, the criteria document and its analysis.
- **Tender dossier (PDF)**: *Shkarko dosjen* downloads the tender's whole story as a PDF
  made on the server: verdict, reasons, evidence, network signals with a small diagram,
  the document (rules vs LLM), "Ma shpjego", facts and a methodology note. The app's fonts
  are embedded, and every page has page numbers and the "risk signal, not proof" footer.
  It never contains analyst labels or notes ([explainer](docs/explainers/platform.md#the-tender-dossier-pdf)).
- **"Ma shpjego"** ("explain it to me"): a short plain-language summary written by an LLM
  from the tender's facts only, with a guard that rejects any number or name not in those facts.
- **Company and institution profiles**: wins, risk mix, most frequent flags, wins per year,
  supplier concentration (HHI) and a leaderboard of institutions.
- **Institution trends** (*Si ka ndryshuar*): yearly tenders, single-bid share, average
  risk and top supplier's share, with a year marked when a metric jumps clearly above the
  institution's own earlier years (years with few tenders are greyed and never marked). The
  leaderboard shows a sparkline of average risk per year and can keep only institutions
  with a recent jump ([explainer](docs/explainers/platform.md#institution-trends-si-ka-ndryshuar)).
- **Company network**: who wins from whom, with communities, possible bid rotation and
  companies with a shared owner. Zoom, pan, full screen.
- **Visual methodology page**: the pipeline, an interactive example, benchmark charts.
- **Accounts**: invite-only, roles (admin / analyst / viewer), forced password change,
  login throttling. Albanian UI, light and dark mode, works on phones.
- **Analyst feedback**: analysts label tenders (confirmed suspicious, false alarm, unclear)
  with a short note; a *Vlerësimet* page compares the labels with the model, measures
  agreement between analysts (Cohen's kappa) and suggests what to review next (active
  learning near the "i lartë" threshold). Labels are kept for a future model and never
  change the frozen scores ([explainer](docs/explainers/feedback.md)).
- **"Eksploro modelin"** (what-if): explores v3 by default (v2 one switch away), with
  sliders for every indicator's weight and threshold, how much a further family of evidence
  counts, the balance between the overall and the subsector rank, and the Isolation Forest
  weight; presets (v3, rules only, without the network signals, within the subsector only);
  and live answers to which tenders enter or leave the top 50 and how far each moves. It is
  computed from the stored values without retraining (the frozen settings give back every
  stored score exactly), stores nothing, and never changes the frozen scores
  ([explainer](docs/explainers/risk-model.md#what-if-exploration-eksploro-modelin)).
- **Monitoring**: Prometheus, Grafana, synthetic checks and alert rules ([below](#monitoring)).

## Architecture

```mermaid
flowchart LR
  subgraph browser[Browser]
    ui[React + TypeScript<br/>Tailwind, Albanian UI]
  end

  subgraph docker[Docker Compose]
    fe[frontend<br/>Vite :5173]
    api[backend<br/>FastAPI :8000]
    db[(PostgreSQL 16)]
    subgraph ai[AI / ML inside the backend]
      risk[Risk models v2 + v3<br/>indicators, Isolation Forest, SHAP]
      netgraph[Company graph<br/>NetworkX: Louvain, HHI, rotation]
      clf[Subsector classifier<br/>TF-IDF + logistic regression]
      docs[Document analysis<br/>rules or LLM]
      explain[Ma shpjego<br/>template or LLM + guard]
    end
    subgraph mon[Monitoring]
      prom[Prometheus]
      graf[Grafana]
      pgx[postgres-exporter]
      bb[blackbox-exporter]
    end
  end

  gen[synthetic/<br/>calibrated generator] -->|dataset JSON| api
  bench[benchmark/<br/>freeze + blind evaluation] -.->|reads answer keys,<br/>never the backend| gen
  llm[(Gemini API,<br/>optional)]

  ui -->|"/api/* (same origin)"| fe --> api --> db
  api --- ai
  docs -.-> llm
  explain -.-> llm
  prom -->|":9464/metrics, internal"| api
  prom --> pgx --> db
  prom --> bb -->|synthetic checks| fe
  graf --> prom
```

Batch jobs (`python -m app.risk.run`, `app.graph.run`, `app.classifier.run`,
`app.documents.run`) compute scores and signals and store them, versioned, in Postgres.
The API only reads them, so pages are fast and every number shown is traceable to a model
version.

## AI and ML methods

| Component | Method | Why |
|---|---|---|
| **Risk model v1** | 7 rule-based red flags from the procurement-integrity literature + an **Isolation Forest** per subsector and procedure; **SHAP** values turn the forest's output into readable reasons | Rules are explainable; the forest finds "unusual" without labelled corruption cases |
| **Risk model v2** (previous) | 11 graded indicators combined as independent evidence (**noisy-OR**): v1's flags, a graded repeat-winner, "upheld appeal, same winner", and three **network signals**. Isolation Forest kept as a 10 % secondary signal. Score = percentile within the subsector | Fixes v1's weak spots found in the benchmark |
| **Risk model v3** (app) | v2's indicators with **bid rotation as turn-taking** (graph 1.3), indicators grouped into **families of evidence** where a second independent family counts double (**corroboration**), and a score that blends the **overall rank with the subsector rank** | Fixes v2's weak spots: rotation not found, accuracy lost to the subsector rank, a weaker top of the list |
| **Company graph** | Bipartite institution-company graph in **NetworkX**: **Louvain** communities, **HHI** supplier concentration, **bid rotation** test (graph 1.2: pairs that take turns at one buyer and never genuinely compete; graph 1.3, for v3: a small group whose winner changes more regularly than chance, with cover bids as support, an **exact permutation test**, **Fisher's method** and **Bonferroni** correction), **shared owners** | Collusion is a pattern between companies, invisible tender by tender |
| **Subsector classifier** | **TF-IDF** (word 1–2-grams + character 2–5-grams) + **logistic regression**, evaluated against the keyword rules on held-out title templates | To test whether ML beats keywords on unseen phrasings (it didn't, see below) |
| **Document analysis** | Extract quantity, unit and tailored requirements ("brand X only") from criteria documents with an **LLM** (Gemini, JSON output), or with **regex rules** when there is no key | Unit prices and tailored specs are classic red flags |
| **"Ma shpjego"** | Facts from the database → fixed template → optional LLM rewrite. The code **rejects** the LLM answer if it adds any number or capitalised name not in the facts; the disclaimer is always added by code | Plain language without hallucinated facts |

Explainers written for the team: [risk model](docs/explainers/risk-model.md),
[graph](docs/explainers/graph.md), [classifier and LLM](docs/explainers/classifier-llm.md),
[platform](docs/explainers/platform.md), [monitoring](docs/explainers/monitoring.md),
[analyst feedback](docs/explainers/feedback.md).

## Benchmark results (honest version)

Every model was **frozen before its answer key was read**. Anomalies are planted in the
synthetic data at positions chosen by a secret seed; the key lives in a separate file that
only [`benchmark/`](benchmark/) reads, after a hash check proves the scores were frozen first.

**Risk model v3, the app's model, on a fresh blind test set (v4, 4 391 tenders, 243
planted anomalies, 5.5 % base rate)**: AUC **0.914**, precision@50 **82 %**, recall in the
top 10 % **64 %**. v3 was frozen first, then the v4 test set was generated with a new
secret seed, and all three models were evaluated once
([full report](docs/benchmark/risk-model-v3-evaluation-v4.md)):

| Metric | v1 | v2 (previous) | v3 (app) |
|---|---:|---:|---:|
| AUC | 0.791 | 0.873 | **0.914** |
| Precision@50 | 66 % | 64 % | **82 %** |
| Precision@200 | 34 % | 39 % | **57 %** |
| Recall in the top 10 % | 44 % | 47 % | **64 %** |

Random ranking would give 5.5 % precision. v3's gains are largest for split purchases and
repeat winners. **It is worse than v1 on rigged single bids** (top 10 %: 87 % vs 100 %),
the cost of letting a second kind of evidence count double. v1 and v2 still reproduce their
frozen outputs exactly. The earlier evaluation of v1 and v2 on the v3 test set is
[here](docs/benchmark/risk-model-v2-evaluation-v3.md).

**What didn't work:**

- **Bid rotation is still mostly missed.** v2's test fired on 11 % of all tenders and
  caught none of the planted rotations. v3's redesigned test fires only when the pattern
  is strong: on v4 it flagged 6 tenders, all planted rotations, but missed 20 of 26
  ([graph explainer](docs/explainers/graph.md#rotation-in-graph-13-turn-taking-of-a-small-group)).
- **The Isolation Forest is close to random** on its own (AUC 0.56 in the first
  benchmark) and slightly *lowered* v1's ranking. That's why v2 keeps it at 10 %.
- **The ML classifier lost to the keyword rules**: on held-out title templates, 50.8 %
  vs 67.0 % accuracy ([report](docs/benchmark/subsector-classifier.md)). On the training
  templates it scored 99.9 %. That gap is the lesson: it had memorised the generator's
  phrasings. The app keeps the rules.
- **Document extraction**: the LLM found tailored requirements with 100 % precision and
  98.8 % recall; the regex rules got 61.9 % / 75.0 %, and dropped to 69 % on quantities
  for phrasings they weren't written for ([report](docs/benchmark/document-extraction-v3.1.md)).

**Limitations.** These numbers measure how well the models find *the anomalies we
planted*, in data from *our own* generator. The people who chose v2's indicators knew
which anomaly types exist. Real procurement fraud is rarer, more varied and unlabelled.
Weights are reasoned, not learned (there are no labelled real cases to learn from). Treat
the results as evidence that the pipeline works end to end, not as a measured detection
rate on real tenders.

## Monitoring

The Docker stack includes **Prometheus**, **Grafana**, **postgres-exporter** and a
**blackbox exporter** that probes the app from outside, like a user. The API records request
count, latency histograms, status codes and in-flight requests per route. It serves them on
an internal port that is never published, so the LAN and Tailscale can't read them.

A provisioned Grafana dashboard covers the four golden signals (latency p50/p95/p99,
traffic, 4xx/5xx errors, saturation), plus database connections, uptime per service and the
probe results. Alert rules watch **symptoms**: failing probes, a 5xx rate above 5 %, p95 above
1 s, and scrape targets that are down. A [load test](scripts/loadtest.py) makes the
dashboard move, and its `db-outage` mode stops Postgres on purpose to show the alerts firing.

![Grafana dashboard during the load test](docs/images/monitoring/02-during-load.png)

Explainer (architecture, RED/USE, SLIs and SLOs, PromQL, interview questions):
[docs/explainers/monitoring.md](docs/explainers/monitoring.md).

## Tech stack

| Layer | |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, Vitest |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, Argon2, PyJWT |
| Data and ML | pandas, NumPy, scikit-learn (Isolation Forest, TF-IDF, logistic regression), SHAP, NetworkX |
| LLM | Google Gemini (`gemini-3.1-flash-lite`) through a provider-neutral client; optional |
| Database | PostgreSQL 16 |
| Monitoring | Prometheus, Grafana, postgres-exporter, blackbox-exporter, prometheus-client |
| Tooling | Docker Compose, GitHub Actions (lint, tests, migrations up/down, compose smoke test), ruff, ESLint, a custom secret scanner in git hooks and CI |

## Run it with Docker

Requirements: Docker with Compose, and Python 3.12 for the data generator.

```sh
git clone https://github.com/FabianHaxhiaj22/hena.git && cd hena
cp .env.example .env      # set the passwords, HENA_SECRET_KEY, the seeds, GRAFANA_ADMIN_PASSWORD
docker compose up -d --build
```

Generate the synthetic data and run the models (the seed is your own secret from `.env`):

```sh
HENA_SYNTH_SEED=<your HENA_SYNTH_SEED_V2> python -m synthetic.generate
docker compose exec backend python -m app.synthetic_load /data/synthetic/dataset_v2.json
docker compose exec backend python -m app.graph.run        # company graph
docker compose exec backend python -m app.risk.run         # risk scores (v2)
docker compose exec backend python -m app.risk.run --model v3   # v3, stored next to v2
python -m synthetic.titles --out data/synthetic/title_corpus.json
docker compose exec backend python -m app.classifier.run   # subsector classifier
HENA_DOCS_SEED=<your HENA_DOCS_SEED> python -m synthetic.documents
docker compose exec backend python -m app.documents.run load /data/synthetic/documents_v3.1.json
docker compose exec backend python -m app.documents.run analyze   # LLM if GEMINI_API_KEY is set, else rules
```

| | |
|---|---|
| App | <http://localhost:5173>. Log in with `HENA_ADMIN_USERNAME` / `HENA_ADMIN_PASSWORD`; you must change the password at first login, then create accounts under *Përdoruesit* |
| Grafana | <http://127.0.0.1:3000> (`GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD`) |
| Prometheus | <http://127.0.0.1:9090> |
| Load test | `python scripts/loadtest.py` (`--mode spike`, `--mode db-outage`) |

The LLM is optional: without `GEMINI_API_KEY`, document analysis uses rules and
"Ma shpjego" uses the template.

Teammates can open the app from the LAN or over Tailscale: only port 5173 listens on all
interfaces, and everything else is bound to `127.0.0.1`. Setup, firewall script and
troubleshooting: [docs/team-access.md](docs/team-access.md). Development setup (git hooks,
running without Docker, tests and linting): [docs/development.md](docs/development.md).

## Synthetic data only

**Every hospital, institution, company, NIPT, tender, appeal and owner in Hëna is
fictional.** The data comes from a generator calibrated to **aggregate statistics** of real
Albanian health procurement 2013–2025: single-bid share, procedure mix, value and
deadline distributions, appeal rates. No real record is copied, loaded or committed.
Tests fail if a real institution, place or company name, or a real NIPT, appears in the
data or the UI. The app says so in its footer. Method:
[docs/synthetic-data.md](docs/synthetic-data.md).

Statistics source: Veljanov & Fazekas (2026), *Public Procurement, Companies, and
Contracting Networks*, Mendeley Data, [doi:10.17632/nfhtfwn5nk.2](https://doi.org/10.17632/nfhtfwn5nk.2),
CC BY-NC-SA 4.0; KPP complaints via the Open Contracting Data Registry, CC BY 4.0. The
files derived from them are listed in [LICENSE-DATA.md](LICENSE-DATA.md).

## Team

| Member | GitHub | Role |
|---|---|---|
| Fabian Haxhiaj | [@FabianHaxhiaj22](https://github.com/FabianHaxhiaj22) | Data pipeline, cloud and monitoring, graph analysis (repo owner) |
| Avni Zeneli | [@Duke-sketch](https://github.com/Duke-sketch) | Risk model and validation |
| Arbi Varvarica | [@A4bi](https://github.com/A4bi) | LLM and platform |

How we work (branches, reviews, commit authorship): [CONTRIBUTING.md](CONTRIBUTING.md).

## Built with AI assistance

Hëna was built with the help of AI tools: Claude Code for writing and reviewing code,
tests and documentation, and Gemini inside the app for document analysis and "Ma shpjego".
The team chose the scope, the methods and the design, and reviewed the work in a pull
request after every phase.

## Repository layout

```
backend/     FastAPI app, models, migrations, risk model, graph, classifier, LLM, metrics
frontend/    React app (Albanian UI)
synthetic/   Calibrated data generator, titles, documents, real-name blocklist
benchmark/   Freeze, reproduction check + blind evaluation (the only code that reads answer keys)
pipeline/    Real-data pipeline used to compute the calibration aggregates (kept, unused by the app)
monitoring/  Prometheus, alert rules, blackbox and Grafana provisioning, dashboard
scripts/     Secret scanner, author switcher, load test, Windows firewall helper
docs/        Explainers, benchmark reports, data model, data source evaluation
```

## License

Code: [MIT](LICENSE). Data derived from the Mendeley dataset: [CC BY-NC-SA 4.0](LICENSE-DATA.md).
Security issues: see [SECURITY.md](SECURITY.md).
