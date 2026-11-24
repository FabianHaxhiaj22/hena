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
   │  python -m synthetic.generate  (seed: HENA_SYNTH_SEED from .env, secret)
   ├──► data/synthetic/dataset.json      fictional data (gitignored)
   └──► data/benchmark/answer_key.json   planted anomalies + true subsectors (gitignored)
            │
   docker compose exec backend python -m app.synthetic_load /data/synthetic/dataset.json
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
- **No document (PDF) links** are generated.

## Planted anomalies (benchmark)

The generator plants six kinds of anomalies on about 5% of tenders:
- rigged single bid
- repeat winner
- split purchases
- bid rotation
- repeated negotiated procedures without notice
- upheld appeal, same winner

The answer key also holds the true subsector of every tender, for the classifier benchmark.

**Blindness:**

- The anomaly positions depend on `HENA_SYNTH_SEED`, which lives only in `.env`. It isn't
  in git and isn't passed to any container. Tests use a different, public seed.
- The answer key is written to `data/benchmark/`. That's never next to the dataset (the
  generator refuses), never committed, and **never mounted into the backend container**.
  The backend only gets `./data/synthetic` read-only.
- `synthetic/tests/test_answer_key.py` fails if any backend, pipeline or frontend code
  mentions the answer key or the benchmark folder, or if compose mounts it.
- The generator code shows *which kinds* of anomalies exist (they are the standard red
  flags anyway). Only the seed reveals *where* they are. The planned benchmark evaluation
  script will be the only reader of the answer key.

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
# 2. generate (seed from .env)
HENA_SYNTH_SEED=... python -m synthetic.generate
python -m pytest synthetic/tests          # includes the real-name checks on the app dataset
# 3. load into the running stack
docker compose exec backend python -m app.synthetic_load /data/synthetic/dataset.json
```
