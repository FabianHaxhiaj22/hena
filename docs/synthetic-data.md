# Synthetic data

Hëna runs **only on synthetic data**. Every hospital, institution, company, NIPT, tender,
bid and appeal in the app is fictional. The app says so in one line in the footer
(*"Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve."*), linked to
the Methodology page. No real tender data is loaded. The Phase 2 pipeline code
(`pipeline/`) stays in the repo but the app doesn't use it.

## How it is made

```
data/raw/ (real files, local, gitignored)
   │  python -m hena_pipeline.calibrate data/raw synthetic/calibration.json
   ▼
synthetic/calibration.json        aggregates only: shares, quantiles, counts (committed)
   │  python -m synthetic.generate  (seed: HENA_SYNTH_SEED_V2 from .env, secret)
   ├──► data/synthetic/dataset_v2.json      fictional data (gitignored)
   └──► data/benchmark/answer_key_v2.json   planted anomalies + true subsectors (gitignored)
            │
   docker compose exec backend python -m app.synthetic_load /data/synthetic/dataset_v2.json
            ▼
         Postgres (dataset = demo, source = synthetic) → app
```

1. **Calibration** (`pipeline/hena_pipeline/calibrate.py`) reads the locally cached real
   files and writes **aggregate statistics only**. No record, name, NIPT or identifier is
   written, and any group with fewer than 10 tenders is suppressed. Health sector =
   CPV starting with 33 **or** a health-institution buyer. The years are 2013–2025;
   earlier years are thin in the source.
2. **Generation** (`synthetic/generate.py`) uses only the Python standard library and
   reads only `calibration.json`. It invents all entities:
   - **Places** are built from syllables, e.g. *Spitali Rajonal Verintina*.
   - **Companies** get three-part brands, e.g. *Floraquisara Farma SHPK*.
   - **NIPTs** use the format `SIN0000042`, which can never be a valid Albanian NIPT
     (letter + 8 digits + letter).
   - **Reference numbers** use the format `SIN-REF-2021-000123`.
3. **Loading** (`backend/app/synthetic_load.py`) replaces the previous synthetic load in
   the database. It refuses a file that looks like the answer key.

### Calibration targets (scale 0.1 → ~4,400 tenders)

| Statistic | Real (aggregate) | Synthetic (app dataset) |
|---|---|---|
| Health tenders per year 2013–2025 | 2,490–5,486 | 1/10 of each year |
| Single-bid share | 25.4% | 25.7% |
| Small Value share | 72.8% | 72.9% |
| Procedure mix | Small Value 72.8%, Request for Proposals 8.9%, Open Local 7.5%, Open Simple 3.8%, Negotiated without Notice 3.5%, Open INT 2.9%, Tickets 0.5% | within ±2 pp (tested) |
| Winning bid, bid/estimate ratio, deadline days | quantiles per procedure | sampled from the same quantiles |
| Bids per lot, supply type | distribution per procedure | same |
| KPP appeals | 0.105 per non-Small-Value tender; decisions VP 82%, VD-P 8%, VD 8% | same rates (±3 pp tested) |
| Buyer–supplier concentration | top supplier holds 21% of a buyer's tenders (median) | similar (buyer "favourite" suppliers) |

`synthetic/tests/test_calibration_fit.py` checks these on every CI run.

### Deliberate deviations

- **Subsectors.** In the real data, 74% of health-sector purchases are "Tjetër" (fuel,
  food, cleaning, maintenance). Imaging, oncology, cardiology and pediatrics are tiny or
  invisible in CPV codes. The synthetic data keeps the real medical-vs-other split but
  gives every medical subsector **at least 4%** of medical tenders, so all nine
  subsectors can be classified and benchmarked.
- **CPV → subsector mapping** (`CPV_SUBSECTOR` in `calibrate.py`) is a judgement call;
  pediatrics has no CPV code.
- **Titles** don't exist in the real dataset. They come from per-subsector Albanian
  templates. About 8% of medical titles are deliberately generic, so classification
  isn't trivial.
- **Losing bidders** aren't in the real dataset (winners only). Synthetic losing bids are
  1–35% above the winning bid.
- **Award and signature dates** aren't in the real dataset. They're assumed: award 5–40
  days after the deadline, signature 5–25 days after the award.
- **Small-value threshold** for split purchases: 800,000 lekë (assumption).
- **Appeals** use the 2021–2025 KPP rate for all years.
- **No document (PDF) links** are generated. Since Phase 3.3 there are short synthetic
  criteria documents for a sample of tenders, see [Tender documents](#tender-documents-phase-33).

## Dataset versions

| Version | Files | Seed (secret, `.env`) | What's in it |
|---|---|---|---|
| v1 | `data/synthetic/dataset.json`, `data/benchmark/answer_key.json` (copies in `data/archive/v1/`, never touched) | `HENA_SYNTH_SEED` | Tenders, bids, appeals, 6 anomaly types. Used for the risk-model v1 benchmark, so **its answer key has been seen**. |
| v2 | `data/synthetic/dataset_v2.json`, `data/benchmark/answer_key_v2.json` | `HENA_SYNTH_SEED_V2` (new) | v1 content generated afresh, plus **anonymous company owners** and a 7th anomaly type, **fake competition**. Answer key read **once**, by the blind replication of the frozen v1 risk model (aggregates per type only), so it is no longer a blind test set. |
| v3 (in the app) | `data/synthetic/dataset_v3.json`, `data/benchmark/answer_key_v3.json` | `HENA_SYNTH_SEED_V3` (new, created after the v2 freeze `1b9a2b5`) | Same generator as v2, new positions (4,416 tenders, fingerprint `ebaa6cbeee94`). Answer key read **once**, by the side-by-side evaluation of frozen v1 and v2 ([report](benchmark/risk-model-v2-evaluation-v3.md)), so it is no longer a blind test set either. |
| v4 | `data/synthetic/dataset_v4.json`, `data/benchmark/answer_key_v4.json` | `HENA_SYNTH_SEED_V4` (new, created after the v3 freeze `2ced18d`) | Same generator, new positions (4,417 tenders, fingerprint `f443d6c38969`), loaded only into a separate database for the evaluation; the app keeps v3. Answer key read **once**, by the side-by-side evaluation of frozen v1, v2 and v3 ([report](benchmark/risk-model-v3-evaluation-v4.md)), so it is spent too: the next test set is **v5**. |

v2 uses a **new** secret seed, so all anomaly positions in v2 were unknown, including those
of the six old types, until the v1 replication read the key ([report](benchmark/risk-model-v1-replication-v2.md)).
**The final risk model v2 must be evaluated on a fresh v3 test set:** freeze v2 first,
then generate v3 with a new secret seed created at that freeze, then evaluate once. That was done on 29.11.2026, and risk model v3 went through the same order on v4 on
07.12.2026. `generate(seed, ownership=False)` / `--no-ownership` reproduces the v1
generator exactly. Ownership uses its own random stream derived from the seed, so with
the same seed the tenders, bids and other anomalies are identical with or without it,
except for the cover bids that fake competition adds (tested in
`synthetic/tests/test_ownership.py`).

## Planted anomalies (benchmark)

The generator plants six kinds of anomalies on about 5% of tenders (v2 adds a seventh,
*fake competition*, see [Company ownership](#company-ownership-v2)):
- rigged single bid
- repeat winner
- split purchases
- bid rotation
- repeated negotiated procedures without notice
- upheld appeal, same winner

The answer key also holds the true subsector of every tender, for the classifier benchmark.

**Blindness:**

- The anomaly positions depend on the secret seed (`HENA_SYNTH_SEED` for v1,
  `HENA_SYNTH_SEED_V2` for v2), which lives only in `.env`. It isn't in git and isn't
  passed to any container. Tests use a different, public seed.
- The answer key is written to `data/benchmark/`. That's never next to the dataset (the
  generator refuses), never committed, and **never mounted into the backend container**.
  The backend only gets `./data/synthetic` read-only.
- `synthetic/tests/test_answer_key.py` fails if any backend, pipeline or frontend code
  mentions the answer key or the benchmark folder, or if compose mounts it.
- The generator code shows *which kinds* of anomalies exist (they are the standard red
  flags anyway). Only the seed reveals *where* they are. The planned benchmark evaluation
  script will be the only reader of the answer key.

## Company ownership (v2)

There are **no real ownership statistics** to calibrate against: the Mendeley and KPP data
have no owners, and real company registers were not used. Everything in this section is
an **assumption**, chosen to be plausible and simple, and set in one place
(`OWNERS_PER_COMPANY` … `FAKE_COMPETITION_MARKUP` in `synthetic/generate.py`).

- **Owners are anonymous codes only**, `P-0001` … `P-0546`. No name exists anywhere,
  real or invented. Codes are numbered in random order, so a code's number says nothing
  about its role. The app never shows a code: only "pronar i përbashkët" (shared owner).
  Tests check the format in both the test data and the app's dataset files.
- **Owners per company:** 1 (62%), 2 (30%) or 3 (8%) before holdings are added. In the
  v2 dataset: 201 companies with 1 owner, 121 with 2, 43 with 3 (88% have 1–2). A company
  that joins a holding while already at 3 owners swaps out an individual owner.
- **Legitimate shared ownership (holding groups):** about **10%** of companies (target
  37 of 365) belong to a holding group of 2 (60%), 3 (30%) or 4 (10%) companies sharing one
  owner. Members are chosen **at random**, but only among companies that **never bid
  in the same tender**. Assumption: a legitimate group submits one offer per tender, not
  several competing ones. A side effect is that groups often span different markets,
  e.g. a pharmacy supplier and a cleaning company.
- **In the v2 dataset** (counted from the dataset, not the answer key): 546 owner codes,
  24 of them shared; 50 companies (14%) share an owner with at least one other company.
- So **outside the planted tenders, companies with a shared owner never bid against
  each other.** `test_shared_owner_bidding_happens_only_in_planted_tenders` checks this.

### Fake competition (7th anomaly type, v2 only)

Companies with a shared owner bidding against each other in the same tender: the
tender only looks competitive.

- Target: one pair per 50 companies (7 for 365 companies; fewer if not enough companies
  qualify). The **winner** must have at least 3
  wins that are not part of any other planted anomaly, and must not win any other
  planted tender. Its **sister** company must be active in one of the winner's
  subsectors and must never have bid against it before. Neither may be in a
  legitimate holding.
- In 2–5 of the winner's tenders, the sister submits a **cover bid** 2–10% above the
  winning bid (it loses; the winner and the winning bid stay the same). The two get a
  new shared owner.
- Tenders already used by another anomaly are never touched, and neither are companies
  that won another planted tender. So the other six types keep exactly their planted
  structure.

**What this means for benchmarking.** By construction, *every* tender where companies
with a shared owner bid against each other is a planted fake-competition tender. Anyone
who has the ownership data and runs the graph can therefore list them: **the positions
of this type are not blind**, unlike the other six. It checks that the whole chain
(ownership → graph → signal → risk model v2) works, not how good a detection method is.
In benchmark reports it is listed separately as **"detectable by rule, by
construction"**, outside the headline numbers (team decision, 29.11.2026; the
planting stays as it is).


## Titles: variation and held-out templates (Phase 3.3)

The v1–v3 titles come from 45 templates written with the same words as the keyword rules,
so any subsector test on them is circular. `synthetic/titles.py` adds three separate steps:

1. **More templates**: 56 new ones (6–8 per subsector, 101 in total), many without the
   keyword stems ("Shërbim servisi për skanerin CT", "Blerje pelenash për të porsalindurit").
2. **A variation step** (`vary`): synonyms ("Blerje" → "Furnizim me", "reagentësh" →
   "reaktivësh"), abbreviations ("lab.", "mat.", "p/"), word order ("Për X: blerje Y",
   swapped "A dhe B"), lot prefixes and suffixes, 0–2 typos, missing diacritics, upper or
   lower case. Redrawn if a typo happens to produce a real place name.
3. **Held-out templates** (`split_templates`, public seed `hena-title-holdout-v1`): about
   30% of the templates per subsector (at least two) are never used for training.

`python -m synthetic.titles --out data/synthetic/title_corpus.json` writes the labelled
corpus for the classifier (public seed `hena-title-corpus-v1`): 40 varied titles per
template, generic titles at 8% of medical ones, and a "seen" split (new variations of the
training templates, for contrast). The labels come from the templates, **not from any
answer key**. Results: [subsector-classifier.md](benchmark/subsector-classifier.md).

The generator has the same step behind `--title-variation` (own random stream; only titles
change; split-purchase series keep one shared title). It is **off by default**, so v1–v3
regenerate exactly (checked for v3). A future v4 should turn it on.

## Tender documents (Phase 3.3)

`synthetic/documents.py` writes short Albanian criteria documents for a sample of supply
tenders ("Mallra") of a dataset:

- object, reference, sometimes the fondi limit
- the main item and its **quantity**, chosen so that quantity × a plausible unit price ≈
  the fondi limit (rounded to two significant digits, as tender quantities usually are)
- technical specifications, delivery terms and qualification criteria, with **distractor
  numbers** (days, months, instalments, pack contents, turnover in lekë)
- in ~25% of documents, 1–2 requirements **tailored to one brand**: a named brand/model
  without "ose ekuivalent", compatibility only with one device, exact dimensions or
  weight without tolerance, authorised distributor of one maker, and others
- legitimate look-alikes (hard negatives): a brand cited "ose ekuivalent", CE/ISO,
  tolerances, "authorisation from the manufacturer"

Brands and models are fictional (syllables, checked against real place names and a list
of real medical brands). The item comes from the tender's title: `TITLE_ITEMS` lists, for
each title that buys goods, the catalogue items such a tender buys ("Blerje karburanti" →
fuel). Generic titles and service titles ("Shërbimi i pastrimit", "Mirëmbajtje e
ndërtesës", which the dataset also files as "Mallra") get no document. Numbers are written
"1.200", "1 200" or "1200", units in several forms.

**Fixed on 2026-12-01 (documents v3.1).** The first v3 documents picked the item at
random from the tender's *subsector*, not its title. In 244 of 300 documents the item
didn't match the title: "Blerje karburanti" got disinfectant detergent, cleaning and
security services got fuel or paper. The LLM's "Ma shpjego" then rightly read the mismatch
as suspicious. Documents v3.1 (same seed, same phrasings) fix this; a test checks that
every document's item is one its title buys.

**Phrasing groups.** `dev` phrasings were written together with the rule-based extractor;
`held_out` phrasings were written and committed only after that extractor was frozen
(`74b6833` → `1ecafbf`), so the evaluation can show how the rules do on wordings they
were not built for.

**Truth kept apart.** The true values go to `data/benchmark/documents_truth_v3.1.json`
(never next to the documents, never mounted into the backend). Only
`benchmark/evaluate_documents.py` reads it, after the extraction outputs are frozen. The
v3 documents use a new secret seed, `HENA_DOCS_SEED`, created after the extractor freeze:

```sh
HENA_DOCS_SEED="$(grep '^HENA_DOCS_SEED=' .env | cut -d= -f2-)" python -m synthetic.documents     --dataset data/synthetic/dataset_v3.json --out data/synthetic/documents_v3.1.json     --truth data/benchmark/documents_truth_v3.1.json -n 300
```

## No real names: tests

`synthetic/tests/test_no_real_names.py` checks:

- every generated institution and company name against
  `synthetic/real_names_blocklist.txt`: 107 Albanian/Kosovar municipalities and towns,
  plus 2,287 real contracting-authority names. No company or person names are in it.
- that no real-format NIPT appears anywhere in the data
- that no real place name appears in titles
- the frontend source for real institution and place names. The two data publishers
  credited on the Methodology page are the only exception.
- **locally, when `data/raw/` exists:** the real company names and NIPTs from the
  Mendeley and KPP files, for both the test dataset and the app's dataset. These names
  never enter the repo, because some are natural persons.

## Attribution and license

Statistics come from:

- Veljanov, Z. & Fazekas, M. (2026). *Public Procurement, Companies, and Contracting
  Networks: Sources, Structure and Documentation*. Mendeley Data, V2.
  doi:[10.17632/nfhtfwn5nk.2](https://doi.org/10.17632/nfhtfwn5nk.2). **CC BY-NC-SA 4.0.**
  The Albanian rows originate from the Public Procurement Agency (app.gov.al).
- Open Contracting Data Registry, *Albania: Public Procurement Commission (PPC)*,
  [publication 134](https://data.open-contracting.org/en/publication/134). **CC BY 4.0.**

The calibration file and the synthetic data derived from it are distributed under
**CC BY-NC-SA 4.0** (share-alike, non-commercial). The app credits both sources on the
Methodology page.

## Regenerating

```sh
# 1. (only if the real aggregates should be refreshed; needs the local raw files)
PYTHONPATH=pipeline python -m hena_pipeline.calibrate data/raw synthetic/calibration.json
PYTHONPATH=pipeline python -m hena_pipeline.blocklist data/raw synthetic/real_names_blocklist.txt
# 2. generate v2 (new secret seed from .env; writes dataset_v2.json + answer_key_v2.json)
HENA_SYNTH_SEED="$(grep '^HENA_SYNTH_SEED_V2=' .env | cut -d= -f2-)" python -m synthetic.generate
#    (v1 exactly as before: --no-ownership --out data/synthetic/dataset.json
#     --answer-key data/benchmark/answer_key.json with HENA_SYNTH_SEED)
python -m pytest synthetic/tests          # includes the real-name checks on the app datasets
# 3. load into the running stack, then recompute the graph
docker compose exec backend python -m app.synthetic_load /data/synthetic/dataset_v2.json
docker compose exec backend python -m app.graph.run
```
