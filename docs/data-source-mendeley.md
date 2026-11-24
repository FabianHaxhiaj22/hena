# Data source evaluation: "Public Procurement, Companies, and Contracting Networks" (Mendeley Data)

*Evaluated 24.11.2026 for Hëna Phase 2. Nothing from this dataset has been loaded into the database yet.*

| | |
|---|---|
| Dataset | Public Procurement, Companies, and Contracting Networks: Sources, Structure and Documentation |
| Landing page | <https://data.mendeley.com/datasets/nfhtfwn5nk> |
| DOI | **10.17632/nfhtfwn5nk.2** (current version 2, published 16.10.2026). Version 1 (`…nfhtfwn5nk.1`, 01.09.2026) also exists. The files evaluated here are version 2. |
| Compiled by | Government Transparency Institute (GTI), NeT-RoL project (EU Horizon, grant 101177405) |
| Original source of the Albanian rows | **https://www.app.gov.al**, the official Public Procurement Agency (every row's `source` field) |
| License | **CC BY-NC-SA 4.0** |

## Verdict

**Usable, and the strongest tender source available to us.** It contains official APP
data for 2010–2025, about **46,800 health-sector tenders**, the winner's NIPT, the winning
bid, the number of bids per lot, procedure types, publication dates and deadlines. It needs
no scraping.

It does **not** replace everything the plan assumed from openprocurement.al:

- no tender title or subject
- no reference number, so no reliable KPP matching
- winning bids only, not every bidder
- no award or signature dates
- no PDF links

The bidder-name field contains people's names (sole traders), so **it must not be loaded**.
Companies are identified by NIPT only.

## 1. License: allowed for a university project

CC BY-NC-SA 4.0 (<https://creativecommons.org/licenses/by-nc-sa/4.0/>) permits sharing and
adapting for **non-commercial** purposes. A university course project qualifies.
Conditions we must meet:

- **Attribution (BY).** Cite the dataset with its creators as listed on the Mendeley page
  and the DOI, and indicate changes. The app's Methodology page and the provenance badge
  link must name the source.
- **Non-commercial (NC).** No commercial use of the data or of anything derived from it.
- **Share-alike (SA).** Any adapted data we redistribute (CSV exports, published derived
  datasets) must also be CC BY-NC-SA 4.0. Our *code* is not affected. The CSV export
  feature (Phase 4) must carry this license and attribution.

## 2. What was downloaded (Albania only)

Only the two Albania files were fetched, through Mendeley's public file API, which
`robots.txt` allows. They're cached under the gitignored `data/raw/mendeley_nfhtfwn5nk/`
and match the published SHA-256 hashes.

| File | Part | Size | Rows | SHA-256 |
|---|---|---|---|---|
| `AL_pp_sanctions_data.csv.gz` | 02 – procurement + sanctions | 19.6 MB | **287,355** | `6075c44b…3bc98d69` (match) |
| `AL_edgelist.csv` | 03 – supplier–buyer network | 6.8 MB | **113,125** edges | `b01f7125…42b72412` (match) |

Albania isn't in part 01 (that part covers BG, DE, IT and PL only).

### Unit of observation

One row = **one winning bid for one lot** of a tender (the dataset's own definition).
Grouping rows by buyer, publication date, deadline, tender value and national procedure
gives ~285,000 distinct tenders, so most tenders have a single lot. There is **no tender
ID column**, so this grouping key is an approximation.

### Years covered

2010–2025 (`tender_year`). Coverage is thin before 2013:

| Year | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| All rows | 3,590 | 4,058 | 3,739 | 20,613 | 35,406 | 23,806 | 21,693 | 20,002 | 22,539 | 19,842 | 17,497 | 16,867 | 18,805 | 18,967 | 20,467 | 19,464 |
| Health rows | 1,158 | 1,358 | 1,057 | 3,483 | 5,523 | 3,513 | 3,463 | 3,309 | 4,099 | 2,613 | 3,775 | 2,777 | 3,197 | 2,773 | 3,354 | 2,764 |

### Fields and missing values

All 54 columns. "Missing" = empty or `NA`. Health = rows identified as health sector (§3).

| Field | Missing (all) | Missing (health) | Notes |
|---|---|---|---|
| `bidder_id` | 0.0% | 0.0% | Winner's **NIPT** (99.9%); consortia = several NIPTs separated by spaces |
| `buyer_id` | 0.0% | | APP contracting-authority UUID |
| `buyer_name` | 0.0% | | Institution name (no people's names found) |
| `bidder_name` | 0.0% | | **Contains people's names (sole traders). Not to be loaded** (§5) |
| `source` | 0.0% | | Always `https://www.app.gov.al` |
| `tender_proceduretype` | 0.0% | | OPEN 89%, APPROACHING_BIDDERS 9%, NEGOTIATED_WITHOUT_PUBLICATION 1% … |
| `tender_nationalproceduretype` | 0.0% | 0.0% | Small Value 71%, Request for Proposals, Open Local, Purchase Tickets, Open Simple, Open INT |
| `tender_supplytype` | 0.0% | | SUPPLIES 61%, SERVICES 31%, WORKS 8% |
| `lot_bidscount` | 0.0% | 0.0% | **Number of bids** |
| `lot_validbidscount` | 0.0% | 0.0% | |
| `tender_publications_firstcallfortenderdate` | 0.0% | 0.0% | ISO date |
| `tender_publications_lastcallfortenderdate` | 0.0% | | |
| `tender_biddeadline` | 0.0% | 0.0% | ISO date |
| `tender_awarddecisiondate` | 100% | 100% | Empty |
| `tender_contractsignaturedate` | 100% | 100% | Empty |
| `award_period_length` | 100% | | Empty |
| `bid_price` | 2.3% | 5.9% | **Winning bid** (original currency, presumably ALL; to be verified against a few APP notices) |
| `bid_price_original` | 2.3% | | Same values as `bid_price` |
| `bid_digiwhist_price_eur` | 1.0% | | Winning bid in EUR |
| `bid_price_ppp` | 2.3% | 5.9% | PPP-adjusted |
| `tender_digiwhist_price_eur` | 1.0% | 1.4% | Tender value in EUR |
| `tender_estimatedprice_ppp` | 8.0% | 3.6% | Estimated value (≈ fondi limit), **PPP-adjusted only**: no lek value |
| `tender_maincpv` | 0.0% | | Only `t`/`f` (a flag, not a code) |
| `tender_cpvs` | 45.7% | 45.9% | CPV codes, comma-separated |
| `tender_awardcriteria_count` | 0.0% | | |
| `tender_isframeworkagreement` | 0.0% | | `t` 2.6% |
| `tender_year` | 0.0% | | |
| `buyer_nuts` | 4.4% | 5.4% | NUTS region (e.g. AL022) |
| `buyer_country` | 3.8% | | |
| `buyer_nutsrobust`, `bidder_nuts`, `bidder_nutsrobust`, `bidder_country`, `bid_isconsortium`, `tender_selectionmethod`, `buyer_buyertype` | 100% | | Empty |
| `tender_indicator_integrity_single_bid` | 0.0% | 0.0% | GTI indicator: 0 = single bid (exactly matches `lot_bidscount` = 1), 100 = more |
| `tender_indicator_integrity_procedure_type` | 0.0% | | GTI indicator |
| `tender_indicator_integrity_contract_modification` | 0.0% | | GTI indicator |
| `tender_indicator_integrity_supplier_share_in_buyer_spending` | 7.7% | 17.2% | GTI indicator |
| `tender_indicator_integrity_advertisement_period` | 84.3% | 87.1% | GTI indicator |
| `…_decision_period`, `…_call_for_tender_publication`, `…_tax_haven`, `…_benfords_law_for_bid_prices`, `…_distinct_market` | 100% | | Empty |
| `sanction_flag` | 0.0% | 0.0% | Yes on 37% of rows (operator has a judicial/arbitration/debarment record) |
| `n_cases`, `first_case_yr`, `last_case_yr`, `filing_date`, `decision_date`, `sanction_id` | 62.9% | | Case details; sensitive (§5) |
| `raw_date_legal_force` | 100% | | Empty |

**Not in the data at all:**
- tender title or subject
- reference number or APP tender ID
- losing bidders (only winners appear, though the bid count is given)
- award and contract-signature dates
- document or PDF links

### Network edgelist (`AL_edgelist.csv`)

Columns: `buyer_node` (`B_<buyer UUID>`), `bidder_node` (`S_<NIPT>`, sometimes several for
consortia), `n_contracts` and `value_eur`, aggregated over the whole period. No column is
missing and there are no names. It can feed the Phase 3 company–institution graph directly.
Shared-owner links still need company registry data.

## 3. Health-sector tenders: yes, identifiable

| Rule | Rows | ≈ Tenders | Buyers |
|---|---|---|---|
| CPV starting with `33` (medical equipment, pharmaceuticals) | 14,372 | 13,763 | 960 |
| Health-institution buyer (hospitals, health centres, ISKSH, FSDKSH, …; rule in `pipeline/hena_pipeline/health.py`) | 44,066 | 42,635 | 533 |
| **CPV 33 OR health buyer** (proposed definition) | **48,216** | **≈ 46,800** | 1,111 |
| CPV 33 AND health buyer | 10,222 | 9,617 | 382 |

- Buyer names carry most of the identification: **22,135 health-buyer rows have no CPV**.
- CPV 33 alone also picks up non-health buyers, such as municipalities and schools buying
  first-aid supplies. That's why the OR set is larger than either rule, and the buyer
  rule's matches need a manual review of the 533 buyer names.
- **Procedure mix of the health set:** Small Value 66%, Open Local 13%, Request for
  Proposals 11%, Open Simple 4%, Negotiated without Notice 3%, Open INT 3%.
- **Competition:** 24.6% of health lots had a single bid.
- **Winners:** 3,119 distinct winning NIPTs. Only 5 health rows are won by consortia.

## 4. Matching to KPP appeals: not by reference number

The dataset has **no reference-number field**, so KPP's `REF-…` numbers cannot be matched
directly.

As a fallback I tested buyer name plus the date embedded in the KPP reference
(`REF-xxxxx-MM-DD-YYYY`), assuming it's the publication date. That assumption is unverified.
Results for the 424 health appeals that have a reference:

| Rule | Unique match | Ambiguous | No match |
|---|---|---|---|
| Buyer + publication date exactly | **34 (8%)** | 24 | rest |
| Buyer + publication date ±7 days | 54 | 268 | |
| Buyer not found in the dataset | | | 79 |

This isn't good enough to treat as "real" links. Even a unique match is a *derived*
link (an inference) and would need the match rule stored as evidence.

**What does match well is companies.** 417 of 425 KPP complainant NIPTs appear as winning
bidders in this dataset, so company-level analysis combining appeals and wins works.

## 5. People's names and sensitive data

- **`bidder_name`: contains natural persons.**
  - Many winners are sole traders registered under their own name.
  - Only 619 of 9,728 distinct names carry a legal form (SHPK, SHA, …).
  - 68% are two-word names.
  - At least 11% start with a common Albanian first name. That's a lower bound, from a
    short list of first names.

  → **Never load this column.** Companies are keyed and displayed by NIPT
  ("Operator ekonomik K12345678A"). A company name is shown only if it comes from a
  source that marks the legal entity.
- **`buyer_name`:** institutions only. No first-name matches.
- **Sanction fields** (`sanction_flag`, `n_cases`, case dates, `sanction_id`): judicial,
  arbitration and debarment records of economic operators. For sole traders these are
  records about identifiable people, data protection law's most sensitive category
  (criminal or court records). **Proposal: don't load them in Phase 2.** If they're wanted
  later, use only `sanction_flag`, only for operators with a legal form, and only as a
  company-level indicator.

## 6. How it would enter the provenance model

The values are copied unaltered from the dataset, so they're `real` data.

| Column | Value |
|---|---|
| `tenders.source` | `gti_mendeley` |
| `source_url` | `https://doi.org/10.17632/nfhtfwn5nk.2` |
| `raw_document_id` | the cached CSV (`raw_documents`: URL, SHA-256, fetch time) |
| `source_tender_id` | deterministic hash of (buyer UUID, publication date, deadline, tender value, national procedure). **The dataset has no tender ID.** |
| Values | `real`, copied unaltered. Winner by NIPT only, `winning_bid` = `bid_price`, `num_bidders` = `lot_bidscount`. `ceiling_value` stays **null**: only a PPP-adjusted estimate exists, no lek value. |
| GTI integrity indicators | not loaded as our red flags (Phase 3 computes its own). Could be kept for validation. |
| `bidder_name` and sanction fields | not loaded (§5) |
| Badge | "Real", with "Burimi: GTI / APP, DOI 10.17632/nfhtfwn5nk.2, CC BY-NC-SA 4.0" |

## 7. Effect on the Hëna plan

| Planned feature | With this dataset |
|---|---|
| Single bidder, non-open procedure, short deadline, repeat winner, winner rotation, split purchases | ✅ Possible (bid counts, procedure, publication date/deadline, winner NIPT, buyer UUID) |
| Bid ≥ X% of ceiling | ⚠️ Only as a PPP ratio (`bid_price_ppp / tender_estimatedprice_ppp`), not in lekë |
| Upheld KPP appeal per tender | ❌ Not by reference; company-level only |
| Subsector classifier (TF-IDF on titles) | ❌ **No titles.** Only CPV (54% filled) and buyer type |
| Unit prices from criteria PDFs | ❌ No document links |
| Network graph, communities, rotation | ✅ Edgelist + winner NIPTs |
| Bidder list per tender | ❌ Winners only |

## Recommendation (for review)

1. **Adopt this dataset as the primary tender source.** Load the ~46,800 health tenders,
   2013–2025 (thin before 2013), with the provenance above. No `bidder_name` and no
   sanction fields.
2. **Keep the KPP appeals** as a separate real source, linked at company level by NIPT.
   Tender-level links only as derived matches with evidence.
3. **Manual collection becomes a gap-filler, not the main source.** Its job would be titles,
   reference numbers and criteria PDF links for a sample (e.g. the KPP-appealed health
   tenders and a stratified sample for the classifier and unit-price work). That's far fewer
   than 300 pages, and it gives labelled examples.
4. **Decide the "health" definition** (CPV 33 OR health buyer is proposed) after reviewing
   the 533 matched buyer names. Decide whether "Small Value" procurements (66% of health
   rows) stay in scope.
5. Verify `bid_price` currency (ALL vs EUR) against 3–5 APP winner notices before loading.

**Open decisions for you:**
- adopt yes/no
- the health definition
- keep or drop Small Value procurements
- sanction fields: drop (recommended) or company-level flag only
- cite v2 or v1
