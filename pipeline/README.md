# pipeline/

Python data + AI pipeline (owner: data pipeline — Fabian; risk model — Avni; LLM — Arbi).

* **Phase 2** – crawler for `openprocurement.al` health tenders (JSON endpoint preferred),
  KPP appeals (OCDS), company data by NIPT. Polite: robots.txt, ≤ 1 request/second,
  generic User-Agent, raw-response cache, resumable runs.
* **Phase 3** – subsector classifier, red flags, unit-price extraction, Isolation Forest,
  SHAP reasons, company–institution graph.

Every value written to the database carries its provenance (`real` / `derived` /
`simulated`); see [docs/data-model.md](../docs/data-model.md).
