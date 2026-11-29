# Risk model: blind benchmark on the synthetic data

_Generated 24.11.2026 23:31 UTC by `benchmark/evaluate.py`._

- **Model:** `risk-1.0-45d70f63b9`, frozen 2026-11-24 23:29 UTC at commit `c7cdf7d5` (scores SHA-256 `540f5760b4856fde…`, verified).
- **Data:** 4413 synthetic tenders. **232 planted anomalous tenders** (5.3%), so a random ranking has precision ≈ 5.3%.
- The model was built and frozen without reading the answer key. This report was produced afterwards and was not used to change the model.

## Precision and recall at k (ranking by the 0–100 score)

| k | Precision@k | Recall@k | Lift over random |
|---|---|---|---|
| 50 | 72.0% | 15.5% | 13.7× |
| 100 | 53.0% | 22.8% | 10.1× |
| 200 | 35.5% | 30.6% | 6.8× |
| 232 | 32.3% | 32.3% | 6.1× |
| 441 | 22.4% | 42.7% | 4.3× |

AUC (planted vs. not planted): **0.800** (0.5 = random).

## Per anomaly type

Recall at k = 232 (the number of planted tenders) and in the top 10%; median rank as a percentage of the list (lower = ranked higher); AUC per type; share of the type's tenders where its matching red flag fired.

| Type | Tenders | Recall@k | Recall top 10% | Median rank | AUC | Matching flag fired |
|---|---|---|---|---|---|---|
| bid_rotation | 18 | 5.6% | 11.1% | 32% | 0.56 | no flag yet |
| negotiated_abuse | 19 | 73.7% | 89.5% | 2% | 0.97 | 100.0% (non_open_procedure) |
| repeat_winner | 96 | 6.2% | 17.7% | 29% | 0.70 | 96.9% (repeat_winner) |
| rigged_single_bid | 39 | 92.3% | 100.0% | 1% | 0.99 | 100.0% (single_bidder, high_bid_ratio, short_deadline) |
| split_purchase | 50 | 36.0% | 46.0% | 12% | 0.85 | 100.0% (split_purchase) |
| upheld_appeal_same_winner | 10 | 0.0% | 10.0% | 31% | 0.65 | 100.0% (upheld_appeal_institution) |

Base rate of each flag over all tenders: `high_bid_ratio` 30.0%, `non_open_procedure` 12.6%, `repeat_winner` 3.8%, `short_deadline` 1.9%, `single_bidder` 25.7%, `split_purchase` 1.1%, `upheld_appeal_institution` 12.4%

## Diagnostics: the two components on their own

Same frozen outputs, ranked by one component only. Not a different model, just a way to see where the signal comes from.

| Ranking | Precision@232 | Recall top 10% | AUC |
|---|---|---|---|
| score | 32.3% | 42.7% | 0.800 |
| rule_component | 42.2% | 57.8% | 0.871 |
| anomaly_component | 8.2% | 13.4% | 0.559 |

## Subsector rules vs. true subsector

Accuracy of the keyword/CPV rules: **99.1%**. Rows = true, columns = assigned.

| true \ assigned | Anestezi | Ilaçet | Imazheria | Kardiologjia | Kirurgjia | Laboratori | Onkologjia | Pediatria | Tjetër | Recall |
|---|---|---|---|---|---|---|---|---|---|---|
| Anestezi | 32 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 6 | 84.2% |
| Ilaçet | 0 | 595 | 0 | 0 | 0 | 0 | 0 | 0 | 17 | 97.2% |
| Imazheria | 0 | 0 | 45 | 0 | 0 | 0 | 0 | 0 | 0 | 100.0% |
| Kardiologjia | 0 | 0 | 0 | 43 | 0 | 0 | 0 | 0 | 2 | 95.6% |
| Kirurgjia | 0 | 0 | 0 | 0 | 96 | 0 | 0 | 0 | 2 | 98.0% |
| Laboratori | 0 | 0 | 0 | 0 | 0 | 161 | 0 | 0 | 9 | 94.7% |
| Onkologjia | 0 | 0 | 0 | 0 | 0 | 0 | 46 | 0 | 1 | 97.9% |
| Pediatria | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 37 | 1 | 97.4% |
| Tjetër | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3320 | 100.0% |

## Interpretation (written after the run; the model was not changed)

**What works.** The top of the list is useful. 72% of the 50 highest-scored tenders are
planted anomalies, 13.7× better than random. Anomalies that show up in a tender's own
fields are caught reliably:
- rigged single bids: 92% recall at k = 232, median rank 1%
- repeated negotiated procedures without notice: 74%
- split purchases: 36% (46% in the top 10%)

**What doesn't.**

1. **The Isolation Forest adds noise, not signal, on this data.** Ranking by the anomaly
   component alone is close to random (AUC 0.56). Mixed in at 40% it *lowers* the AUC from
   0.871 (rules alone) to 0.800. The planted anomalies are combinations the forest doesn't
   see as unusual: the tenders inside one buyer–supplier pattern look normal one by one.
2. **Patterns that need many tenders together are missed.** The repeat-winner flag fires on
   97% of those tenders, but on its own (weight 0.30) it doesn't lift a tender into the top.
   Bid rotation has no flag at all yet (6% recall). That's network work, planned for the
   graph part of Phase 3.
3. **The institution-level appeal flag is too broad.** It fires on 12.4% of all tenders, so
   "upheld appeal, same winner" is not found (0% recall at k = 232). A tender-level check
   (an upheld appeal, and yet the same winner) would be needed.
4. **Two flags fire too often to carry much information:** bid ≥ 98% of ceiling (30% of
   tenders) and single bidder (25.7%, which is realistic for Albania).
5. **Normalising within the subsector** makes the scores comparable across subsectors, but
   in the big "Tjetër" subsector an anomaly competes with ~3,300 tenders.

**How blind was it?** The *positions* of the anomalies were blind: they depend on a secret
seed, and the answer key was read for the first time by this script, after the freeze
(see the commit order). The *types* were not blind, because the same project wrote the
generator. The red flags are standard procurement red flags, but the designer knew which
patterns had been planted. The subsector accuracy (99.1%) is **not** meaningful for real
data: the titles come from templates and the keyword rules were written with the same
vocabulary.

**Next version (needs a new freeze and a fresh evaluation).**
- Lower the anomaly weight, or use the forest only as a tie-breaker.
- Add tender-level appeal and rotation/network flags.
- Let repeat-winner evidence accumulate across a buyer–supplier pair.

Because this answer key has now been seen, a tuned v2 must be evaluated on a **newly
generated dataset with a new secret seed**. Otherwise its numbers would be optimistic.

**Update 29.11.2026.** The unchanged frozen model was replicated blind on the v2 dataset
(new seed): [risk-model-v1-replication-v2.md](risk-model-v1-replication-v2.md). That read
the v2 key, so the final v2 model must be evaluated on a fresh **v3** test set, generated
with a new seed at its freeze.
