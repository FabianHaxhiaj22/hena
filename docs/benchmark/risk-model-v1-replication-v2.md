# Risk model v1: blind replication on the v2 synthetic data

_Generated 29.11.2026 11:32 UTC by `benchmark/evaluate.py`._

- **Model:** `risk-1.0-45d70f63b9`, frozen 2026-11-29 11:31 UTC at commit `96fb941e` (scores SHA-256 `f0a98c1553a3bb0a…`, verified).
- **Data:** 4387 synthetic tenders. **241 planted anomalous tenders** (5.5%), so a random ranking has precision ≈ 5.5%.
- The model was built and frozen without reading the answer key. This report was produced afterwards and was not used to change the model.
- **Dataset:** seed fingerprint `75acfc18f89a`, checked against the answer key.
- **28 tenders of a type detectable by rule, by construction** are left out of all headline numbers; see the last section.

## Precision and recall at k (ranking by the 0–100 score)

| k | Precision@k | Recall@k | Lift over random |
|---|---|---|---|
| 50 | 78.0% | 16.2% | 14.2× |
| 100 | 55.0% | 22.8% | 10.0× |
| 200 | 35.0% | 29.0% | 6.4× |
| 241 | 32.0% | 32.0% | 5.8× |
| 438 | 22.8% | 41.5% | 4.2× |

AUC (planted vs. not planted): **0.758** (0.5 = random).

## Per anomaly type

Recall at k = 241 (the number of planted tenders) and in the top 10%; median rank as a percentage of the list (lower = ranked higher); AUC per type; share of the type's tenders where its matching red flag fired.

| Type | Tenders | Recall@k | Recall top 10% | Median rank | AUC | Matching flag fired |
|---|---|---|---|---|---|---|
| bid_rotation | 25 | 16.0% | 24.0% | 28% | 0.63 | no flag yet |
| negotiated_abuse | 21 | 85.7% | 95.2% | 2% | 0.97 | 100.0% (non_open_procedure) |
| repeat_winner | 96 | 6.2% | 17.7% | 36% | 0.60 | 71.9% (repeat_winner) |
| rigged_single_bid | 39 | 97.4% | 100.0% | 1% | 0.99 | 100.0% (single_bidder, high_bid_ratio, short_deadline) |
| split_purchase | 50 | 22.0% | 32.0% | 19% | 0.79 | 100.0% (split_purchase) |
| upheld_appeal_same_winner | 10 | 0.0% | 20.0% | 24% | 0.77 | 100.0% (upheld_appeal_institution) |

Base rate of each flag over all tenders: `high_bid_ratio` 29.2%, `non_open_procedure` 12.4%, `repeat_winner` 3.1%, `short_deadline` 1.6%, `single_bidder` 24.8%, `split_purchase` 1.2%, `upheld_appeal_institution` 9.3%

## Diagnostics: the two components on their own

Same frozen outputs, ranked by one component only. Not a different model, just a way to see where the signal comes from.

| Ranking | Precision@241 | Recall top 10% | AUC |
|---|---|---|---|
| score | 32.0% | 41.5% | 0.758 |
| rule_component | 34.4% | 54.4% | 0.831 |
| anomaly_component | 8.3% | 16.6% | 0.561 |

## Detectable by rule, by construction (outside the headline numbers)

Every tender where companies with a shared owner bid against each other is planted fake competition (legitimate holdings never compete, by assumption), so a rule that reads the ownership data finds them all. This checks the data chain, not a detection method. Model columns: how the frozen model ranks these tenders in the full list (it has no ownership input).

| Type | Tenders | Model: recall top 10% | Model: median rank | Model: AUC | Rule: recall | Rule: precision |
|---|---|---|---|---|---|---|
| fake_competition | 28 | 0.0% | 79% | 0.33 | 100.0% | 100.0% |

## Interpretation (written after the run; the model was not changed)

**What this is.** The same frozen model as the first benchmark (`risk-1.0-45d70f63b9`,
frozen 24.11.2026 at commit `c7cdf7d5`; `backend/app/risk/` is unchanged since) was run on
the **v2 dataset**, generated with a **new secret seed**. The date and commit above belong
to the *replication freeze*: it pins the model's v2 outputs
(`benchmark/freeze_v1_on_v2.json`, committed before this evaluation read the v2 answer
key). `freeze.py --expect-model` refused to run unless the model version and configuration
were exactly those of the first freeze. Only aggregate numbers per anomaly type are
reported; no tender-level results.

**Does v1 replicate?** Largely yes. Compared with the first benchmark (v1 data):

| | v1 data (first benchmark) | v2 data (this replication) |
|---|---|---|
| Precision@50 | 72.0% | 78.0% |
| Precision@k (k = planted) | 32.3% | 32.0% |
| AUC | 0.800 | 0.758 |
| AUC, rules only | 0.871 | 0.831 |
| AUC, Isolation Forest only | 0.559 | 0.561 |

- The same types are found well: rigged single bids (97% recall at k) and repeated
  negotiated procedures (86%).
- The same types are missed: repeat winners (6%) and "upheld appeal, same winner" (0% at k).
- Split purchases are weaker here (22% at k vs. 36%).
- Bid rotation is slightly higher (16% vs. 6%), with only 25 tenders and still no
  rotation flag, so read this as noise.
- The Isolation Forest is again close to random, and blending it in again lowers the
  AUC, from 0.83 for rules alone to 0.76.

The first benchmark's conclusions hold on fresh positions.

**Fake competition** (28 tenders, outside the headline). The rule (two bidders share an
owner) finds 100% of them with 100% precision. That's by construction, not a result. The
v1 model ranks them *below* random (AUC 0.33). It has no ownership input, and these
tenders always have at least two bids, so the single-bidder flag never fires on them.

**What this replication can't show.** It is the same generator, with the same anomaly
types and the same designers. Only the positions are new. It confirms that v1's numbers
were not luck of one seed. It says nothing about real tenders.

**Consequence for risk model v2.** The v2 answer key has now been read by this
evaluation, so the v2 dataset is no longer a blind test set. **The final risk model v2 must
be evaluated on a fresh v3 test set, generated with a new secret seed at the time v2 is
frozen** (freeze first, then generate v3, then evaluate once).
