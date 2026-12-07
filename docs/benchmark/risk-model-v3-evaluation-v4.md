# Risk models v1, v2 and v3: blind evaluation on the v4 test set

_Generated 07.12.2026 15:09 UTC by `benchmark/evaluate.py`._

- **v1:** `risk-1.0-45d70f63b9`, outputs frozen 2026-12-07 15:09 UTC at commit `82de7cea` (scores SHA-256 `d3887583c5b5a042…`, verified).
- **v2:** `risk-2.0-a238e5f66b`, outputs frozen 2026-12-07 15:09 UTC at commit `82de7cea` (scores SHA-256 `bd2b9f10e7dfc49f…`, verified).
- **v3:** `risk-3.0-a86e9cab8d`, outputs frozen 2026-12-07 15:09 UTC at commit `82de7cea` (scores SHA-256 `58059ad29ed81367…`, verified).
- **Dataset:** seed fingerprint `f443d6c38969`, checked against the answer key.
- **Data:** 4391 synthetic tenders in the headline. **243 planted anomalous tenders** (5.5%), so a random ranking has precision ≈ 5.5%.
- **26 tenders of a type detectable by rule, by construction** are left out of all headline numbers; see the last section.
- The models were built and frozen without reading this answer key. This report was produced afterwards and was not used to change either model.

## Headline (ranking by the 0–100 score)

| Metric | v1 | v2 | v3 |
|---|---|---|---|
| Precision@50 | 66.0% | 64.0% | 82.0% |
| Precision@100 | 51.0% | 56.0% | 71.0% |
| Precision@200 | 33.5% | 39.0% | 57.0% |
| Precision@243 | 30.9% | 34.6% | 50.6% |
| Precision@439 | 24.4% | 26.2% | 35.5% |
| Recall@243 | 30.9% | 34.6% | 50.6% |
| Recall top 10% (439) | 44.0% | 47.3% | 64.2% |
| AUC | 0.791 | 0.873 | 0.914 |

## Per anomaly type

Recall at k = 243 (the number of planted tenders), recall in the top 10%, median rank as a percentage of the list (lower = ranked higher), and AUC per type.

| Type | Tenders | Recall@k v1 | Recall@k v2 | Recall@k v3 | Top 10% v1 | Top 10% v2 | Top 10% v3 | Median rank v1 | Median rank v2 | Median rank v3 | AUC v1 | AUC v2 | AUC v3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bid_rotation | 26 | 7.7% | 3.8% | 23.1% | 15.4% | 3.8% | 26.9% | 42% | 44% | 38% | 0.59 | 0.57 | 0.66 |
| negotiated_abuse | 20 | 50.0% | 55.0% | 80.0% | 75.0% | 70.0% | 80.0% | 6% | 5% | 2% | 0.92 | 0.92 | 0.96 |
| repeat_winner | 95 | 10.5% | 17.9% | 36.8% | 29.5% | 34.7% | 50.5% | 23% | 14% | 9% | 0.73 | 0.85 | 0.89 |
| rigged_single_bid | 39 | 92.3% | 74.4% | 71.8% | 100.0% | 92.3% | 87.2% | 1% | 1% | 3% | 0.99 | 0.97 | 0.96 |
| split_purchase | 53 | 26.4% | 41.5% | 64.2% | 32.1% | 50.9% | 86.8% | 24% | 9% | 3% | 0.77 | 0.90 | 0.96 |
| upheld_appeal_same_winner | 10 | 30.0% | 40.0% | 40.0% | 40.0% | 40.0% | 50.0% | 37% | 15% | 15% | 0.69 | 0.89 | 0.90 |

Share of each type's tenders where its matching indicator fired (v2, v3: strength > 0):

| Type | v1 | v2 | v3 |
|---|---|---|---|
| bid_rotation | no indicator | 0.0% (bid_rotation) | 23.1% (bid_rotation) |
| negotiated_abuse | 100.0% (non_open_procedure) | 100.0% (non_open_procedure) | 100.0% (non_open_procedure) |
| repeat_winner | 100.0% (repeat_winner) | 100.0% (repeat_winner) | 100.0% (repeat_winner) |
| rigged_single_bid | 100.0% (single_bidder, high_bid_ratio, short_deadline) | 100.0% (single_bidder, high_bid_ratio, short_deadline) | 100.0% (single_bidder, high_bid_ratio, short_deadline) |
| split_purchase | 100.0% (split_purchase) | 100.0% (split_purchase) | 100.0% (split_purchase) |
| upheld_appeal_same_winner | 100.0% (upheld_appeal_institution) | 100.0% (upheld_appeal_same_winner) | 100.0% (upheld_appeal_same_winner) |

Base rate of each indicator over the headline tenders:

- v1: `high_bid_ratio` 28.9%, `non_open_procedure` 13.3%, `repeat_winner` 3.4%, `short_deadline` 1.5%, `single_bidder` 26.2%, `split_purchase` 1.2%, `upheld_appeal_institution` 8.1%
- v2: `bid_rotation` 2.3%, `buyer_concentration` 6.4%, `high_bid_ratio` 28.9%, `non_open_procedure` 13.3%, `repeat_winner` 13.3%, `short_deadline` 1.5%, `single_bidder` 26.2%, `split_purchase` 1.2%, `upheld_appeal_institution` 7.4%, `upheld_appeal_same_winner` 0.8%
- v3: `bid_rotation` 0.1%, `buyer_concentration` 6.4%, `high_bid_ratio` 28.9%, `non_open_procedure` 13.3%, `repeat_winner` 13.3%, `short_deadline` 1.5%, `single_bidder` 26.2%, `split_purchase` 1.2%, `upheld_appeal_institution` 7.4%, `upheld_appeal_same_winner` 0.8%

## Diagnostics: the components on their own

Same frozen outputs, ranked by one component only. Not different models, just a way to see where the signal comes from.

| Model | Ranking | Precision@243 | Recall top 10% | AUC |
|---|---|---|---|---|
| v1 | score | 30.9% | 44.0% | 0.791 |
| v1 | rule_component | 29.2% | 56.0% | 0.868 |
| v1 | anomaly_component | 8.2% | 14.8% | 0.571 |
| v2 | score | 34.6% | 47.3% | 0.873 |
| v2 | rule_component | 51.9% | 75.3% | 0.918 |
| v2 | anomaly_component | 8.2% | 14.8% | 0.571 |
| v3 | score | 50.6% | 64.2% | 0.914 |
| v3 | rule_component | 63.8% | 72.0% | 0.934 |
| v3 | anomaly_component | 8.2% | 14.8% | 0.571 |

## Detectable by rule, by construction (outside the headline numbers)

Every tender where companies with a shared owner bid against each other is planted fake competition (legitimate holdings never compete, by assumption), so a rule that reads the ownership data finds them all. This checks the data chain, not a detection method. Model columns: how each model ranks these tenders in the full list; v2 and v3 have the shared-owner indicator as an input, v1 has no ownership input.

| Type | Tenders | Model | Recall top 10% | Median rank | AUC | Indicator fired | Rule: recall | Rule: precision |
|---|---|---|---|---|---|---|---|---|
| fake_competition | 26 | v1 | 7.7% | 62% | 0.44 | no indicator | 100.0% | 100.0% |
| fake_competition | 26 | v2 | 42.3% | 14% | 0.87 | 100.0% (shared_owner_cobid) | 100.0% | 100.0% |
| fake_competition | 26 | v3 | 42.3% | 15% | 0.88 | 100.0% (shared_owner_cobid) | 100.0% | 100.0% |

## Interpretation (written after the run; no model was changed)

**What was done, in order** (the git history shows it): v3 designed and committed with a
domain reason for every choice, v1 and v2 re-run on the v3 test set and checked to give
their frozen outputs field by field (`benchmark/reproduce.py`), v3 frozen
(`benchmark/freeze_v3.json`, commit `2ced18d`), **then** a new secret seed
(`HENA_SYNTH_SEED_V4`, only in `.env`) and the v4 test set, then all three outputs frozen
(`351001e`, each with `--expect-model` against its own earlier freeze), then this one
evaluation. Only per-type aggregates are reported.

**Headline: v3 is better than v1 and v2 on every headline number.**

| | v1 | v2 | v3 |
|---|---:|---:|---:|
| AUC | 0.791 | 0.873 | **0.914** |
| Precision@50 | 66% | 64% | **82%** |
| Recall in the top 10% | 44% | 47% | **64%** |

**The three fixes, one by one.**

1. **Bid rotation (graph 1.3).** Over all 4,417 tenders, v3's rotation indicator fired on
   **6 tenders, and all 6 are planted rotation tenders** (6 of 26, 23%). v2's graph 1.2
   fired on 103 tenders here and caught none of the 26. The new test is precise but still
   misses most planted rotations (20 of 26), and the type's AUC is only 0.66. That is the
   strictness the design chose (1% error per buyer market, at least 3 turns each), and it
   was not loosened. Small or irregular rotations stay invisible to this test (graph
   explainer, limitation 3).
2. **Overall level plus subsector.** The gap between the rule component alone and the final
   score shrank: AUC 0.934 vs 0.914 in v3, against 0.918 vs 0.873 in v2. At the top it is
   still there: precision@243 is 63.8% for v3's rule component and 50.6% for its score.
3. **Corroboration across families.** The top of the list is clearly better: precision@50
   82% (v2 64%), precision@100 71% (v2 56%). The biggest per-type gains are where a scheme
   leaves evidence in two families: split purchases (top 10%: 51% → 87%), repeat winners
   (35% → 51%) and negotiated procedures (recall@k 55% → 80%).

**What got worse: rigged single bids.** Recall at k fell from 92% (v1) and 74% (v2) to 72%
(v3), the top-10% recall from 100% and 92% to 87%, and the AUC from 0.99 to 0.96. These
tenders show their evidence in **one** family (single bidder, bid at the ceiling, short
deadline are all "competition"). v3 deliberately counts a second family double, so tenders
with evidence from two mechanisms now rank above some of them. This is the price of the
corroboration rule, and it is the honest trade-off to discuss: one very strong family
against two moderate ones.

**Fake competition** (26 tenders, outside the headline): v3 ranks it like v2 (AUC 0.88 vs
0.87, 42% in the top 10%). Both have the shared-owner input, which finds these tenders by
construction.

**v2 replicates.** On v4, v2 gives AUC 0.873 and precision@50 64%, against 0.888 and 58% on
v3: the same picture on fresh positions.

**What this evaluation can't show.** It is one dataset from the same generator, with the
same seven anomaly types. The positions were blind (a new secret seed, created after the
freeze), but the types were known. The three fixes were chosen *because* of the per-type
results on v3, so the gains on the targeted types are the least surprising part. The
rotation gain is 6 tenders. Nothing here measures performance on real tenders.

v4's key has now been read: any change made because of these numbers needs a v5 test set.
