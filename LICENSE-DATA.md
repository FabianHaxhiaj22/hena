# Data license

The **code** in this repository is under the [MIT License](LICENSE). The **data** listed
below is not. It is adapted from a dataset licensed under Creative Commons
Attribution-NonCommercial-ShareAlike 4.0, so it carries the same license:
**[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)**.

## Source

Veljanov & Fazekas (2026). *Public Procurement, Companies, and Contracting Networks:
Sources, Structure and Documentation*. Mendeley Data, version 2.
[doi:10.17632/nfhtfwn5nk.2](https://doi.org/10.17632/nfhtfwn5nk.2). CC BY-NC-SA 4.0.
Compiled by the Government Transparency Institute from the official Albanian Public
Procurement Agency (APP) data.

KPP (Public Procurement Commission) complaint statistics come from the Open Contracting
Data Registry, publication 134, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Files under CC BY-NC-SA 4.0

| File | What it is | Changes made |
|---|---|---|
| [`synthetic/calibration.json`](synthetic/calibration.json) | Aggregate statistics (shares, distributions; every cell has at least 10 tenders), used to calibrate the synthetic data | Filtered to the health sector, aggregated, no records |
| [`synthetic/real_names_blocklist.txt`](synthetic/real_names_blocklist.txt) | Names of real contracting authorities (public bodies) and places that the synthetic data must never use | Institution names only; no company or person names |
| Synthetic datasets produced by `python -m synthetic.generate` (not committed) | Fictional tenders generated from a model calibrated to `calibration.json` | Generated, not copied |
| CSV exports from the app (`/api/tenders/export.csv`) | Rows of the synthetic dataset | The export carries this license and the attribution |
| Tender dossiers from the app (`/api/tenders/{id}/dossier.pdf`) | One synthetic tender, its scores and evidence, as a PDF | The methodology section names the source and this license |

Each committed file above states the license and the source in its own header or metadata.

## What the license allows

You may share and adapt these files for **non-commercial** purposes, as long as you **credit
the source** (above) and **share your adaptations under the same license**.

## No real records

No record of the source dataset is stored in this repository: no tender, company, NIPT,
bidder name or person. The raw files were only ever kept locally (`data/raw/`, gitignored)
to compute the aggregates. See [docs/data-source-mendeley.md](docs/data-source-mendeley.md)
and [docs/synthetic-data.md](docs/synthetic-data.md).
