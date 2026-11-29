# Risk model v1 and v2: blind evaluation on the v3 test set

_Generated 29.11.2026 18:32 UTC by `benchmark/evaluate.py`._

- **v1:** `risk-1.0-45d70f63b9`, outputs frozen 2026-11-29 18:32 UTC at commit `e566b24b` (scores SHA-256 `d453e48b67c3a74b…`, verified).
- **v2:** `risk-2.0-a238e5f66b`, outputs frozen 2026-11-29 18:32 UTC at commit `e566b24b` (scores SHA-256 `89b6b392998d6680…`, verified).
- **Dataset:** seed fingerprint `ebaa6cbeee94`, checked against the answer key.
- **Data:** 4388 synthetic tenders in the headline. **214 planted anomalous tenders** (4.9%), so a random ranking has precision ≈ 4.9%.
- **28 tenders of a type detectable by rule, by construction** are left out of all headline numbers; see the last section.
- The models were built and frozen without reading this answer key. This report was produced afterwards and was not used to change either model.

## Headline (ranking by the 0–100 score)

| Metric | v1 | v2 |
|---|---|---|
| Precision@50 | 68.0% | 58.0% |
| Precision@100 | 52.0% | 50.0% |
| Precision@200 | 35.0% | 41.0% |
| Precision@214 | 34.6% | 39.7% |
| Precision@438 | 21.7% | 25.8% |
| Recall@214 | 34.6% | 39.7% |
| Recall top 10% (438) | 44.4% | 52.8% |
| AUC | 0.821 | 0.888 |

## Per anomaly type

Recall at k = 214 (the number of planted tenders), recall in the top 10%, median rank as a percentage of the list (lower = ranked higher), and AUC per type.

| Type | Tenders | Recall@k v1 | Recall@k v2 | Top 10% v1 | Top 10% v2 | Median rank v1 | Median rank v2 | AUC v1 | AUC v2 |
|---|---|---|---|---|---|---|---|---|---|
| bid_rotation | 16 | 12.5% | 0.0% | 25.0% | 0.0% | 44% | 44% | 0.62 | 0.60 |
| negotiated_abuse | 19 | 42.1% | 36.8% | 57.9% | 68.4% | 7% | 7% | 0.91 | 0.92 |
| repeat_winner | 77 | 14.3% | 28.6% | 28.6% | 45.5% | 20% | 12% | 0.76 | 0.86 |
| rigged_single_bid | 39 | 92.3% | 89.7% | 94.9% | 94.9% | 1% | 2% | 0.99 | 0.98 |
| split_purchase | 53 | 28.3% | 32.1% | 34.0% | 41.5% | 16% | 13% | 0.80 | 0.87 |
| upheld_appeal_same_winner | 10 | 20.0% | 40.0% | 30.0% | 60.0% | 30% | 9% | 0.69 | 0.90 |

Share of each type's tenders where its matching indicator fired (v2: strength > 0):

| Type | v1 | v2 |
|---|---|---|
| bid_rotation | no indicator | 0.0% (bid_rotation) |
| negotiated_abuse | 100.0% (non_open_procedure) | 100.0% (non_open_procedure) |
| repeat_winner | 97.4% (repeat_winner) | 97.4% (repeat_winner) |
| rigged_single_bid | 100.0% (single_bidder, high_bid_ratio, short_deadline) | 100.0% (single_bidder, high_bid_ratio, short_deadline) |
| split_purchase | 100.0% (split_purchase) | 100.0% (split_purchase) |
| upheld_appeal_same_winner | 100.0% (upheld_appeal_institution) | 100.0% (upheld_appeal_same_winner) |

Base rate of each indicator over the headline tenders:

- v1: `high_bid_ratio` 28.9%, `non_open_procedure` 13.2%, `repeat_winner` 3.5%, `short_deadline` 1.7%, `single_bidder` 27.1%, `split_purchase` 1.2%, `upheld_appeal_institution` 10.5%
- v2: `bid_rotation` 10.9%, `buyer_concentration` 2.9%, `high_bid_ratio` 28.9%, `non_open_procedure` 13.2%, `repeat_winner` 13.1%, `short_deadline` 1.7%, `single_bidder` 27.1%, `split_purchase` 1.2%, `upheld_appeal_institution` 9.9%, `upheld_appeal_same_winner` 0.6%

## Diagnostics: the components on their own

Same frozen outputs, ranked by one component only. Not different models, just a way to see where the signal comes from.

| Model | Ranking | Precision@214 | Recall top 10% | AUC |
|---|---|---|---|---|
| v1 | score | 34.6% | 44.4% | 0.821 |
| v1 | rule_component | 42.5% | 62.6% | 0.890 |
| v1 | anomaly_component | 8.9% | 17.8% | 0.611 |
| v2 | score | 39.7% | 52.8% | 0.888 |
| v2 | rule_component | 60.3% | 72.9% | 0.941 |
| v2 | anomaly_component | 8.9% | 17.8% | 0.611 |

## Detectable by rule, by construction (outside the headline numbers)

Every tender where companies with a shared owner bid against each other is planted fake competition (legitimate holdings never compete, by assumption), so a rule that reads the ownership data finds them all. This checks the data chain, not a detection method. Model columns: how each model ranks these tenders in the full list; v2 has the shared-owner indicator as an input, v1 has no ownership input.

| Type | Tenders | Model | Recall top 10% | Median rank | AUC | Indicator fired | Rule: recall | Rule: precision |
|---|---|---|---|---|---|---|---|---|
| fake_competition | 28 | v1 | 3.6% | 78% | 0.33 | no indicator | 100.0% | 100.0% |
| fake_competition | 28 | v2 | 25.0% | 21% | 0.79 | 100.0% (shared_owner_cobid) | 100.0% | 100.0% |
