# The risk model, explained

*For Avni, who owns the risk model. Plain language first, details after.*

## What it does in one paragraph

For every tender in the database, the model gives a **score from 0 to 100** and a short
list of **reasons**. A high score means "this tender looks unusual in ways that often go
with procurement risk", **not** "this tender is corrupt" (*tregues rreziku, jo provë
korrupsioni*). The score comes from two sources:
- **red flags:** simple, explainable rules
- **an anomaly detector:** an Isolation Forest that notices tenders unlike their peers

The 0–100 is a **rank within the tender's subsector**. A score of 95 means "riskier than
95% of tenders in the same subsector".

## How it works, step by step

Code: `backend/app/risk/`. Run it with
`docker compose exec backend python -m app.risk.run --export /data/scores/scores.json`.

1. **Load.** Read all synthetic tenders and KPP appeals from the database
   (`run.py: load_frames`).
2. **Subsector.** Give every tender one of the 9 subsectors with keyword rules on the
   title, then CPV-code prefixes, else "Tjetër" (`subsector.py`). This is the simple
   baseline. The trained classifier comes later in Phase 3.
3. **Red flags** (`flags.py`). Seven yes/no checks, each with a threshold you can change
   in `config.py`:

   | Flag | Fires when (default) |
   |---|---|
   | Single bidder | only 1 bid |
   | Bid close to ceiling | winning bid ≥ 98% of the *fondi limit* |
   | Short deadline | days to submit < 50% of the median for that procedure type |
   | Repeat winner | one company wins ≥ 50% (and ≥ 4) of an institution's ≥ 5 tenders in a subsector |
   | Non-open procedure | negotiated without notice, or request for proposals |
   | Split purchases | ≥ 3 small-value tenders by one institution in one subsector within 30 days, each at 80–100% of the 800,000-lekë threshold |
   | Upheld appeal (institution) | the institution had an upheld KPP appeal in the year before (or this tender has one) |

   Every flag stores its observed value and threshold in `red_flags`, so the app can show
   e.g. "oferta = 99% e fondit limit (prag: 98%)".
4. **Rule component.** Add up the weights of the flags that fired (e.g. single bidder 0.30,
   split purchase 0.35), capped at 1.
5. **Anomaly component** (`anomaly.py`). For each group of similar tenders (same subsector
   and procedure type; groups under 60 tenders are pooled), train an **Isolation Forest**
   on six numbers:
   - bid/ceiling ratio
   - number of bids
   - deadline length
   - contract value
   - the winner's share at this institution
   - the winner's share in the subsector

   The forest outputs how unusual each tender is. We turn that into a percentile inside
   the group (0–1).
6. **Combine.** `raw = 0.6 × rules + 0.4 × anomaly`. Then `score` = percentile of `raw`
   within the subsector × 100 (`score.py`).
7. **Reasons (SHAP).**
   - **SHAP** explains the forest's output for each tender, one feature at a time. For
     example, "the winner's share at this institution pushed this tender towards
     unusual".
   - **Exact split:** the raw score splits *exactly* into flag contributions plus feature
     contributions. The top 4 are stored as the reasons in `risk_scores.reasons`.
   - **Unremarkable tenders:** a tender with no signal gets the reason "Asnjë sinjal
     rreziku…", so every tender has at least one reason.
8. **Store and export.** Write `subsector_labels`, `red_flags` (7 per tender) and
   `risk_scores`. Optionally export a JSON with only tender keys and outputs, for the
   benchmark.

## Why these methods

- **Red flags** are what auditors and the research literature already use (single
  bidding, short deadlines, non-open procedures, splitting). They're transparent, and
  every one can be checked by hand.
- **Isolation Forest** finds unusual tenders without labelled examples of corruption,
  which we don't have. It's fast, works with mixed scales, and has few settings.
  Training it *per subsector and procedure* stops it from flagging, say, every large
  open tender just because large open tenders are rare overall.
- **SHAP** turns the forest's output into reasons a person can read. It has a solid
  theory behind it (Shapley values), and the TreeExplainer computes it exactly for tree
  models.
- **Percentile within the subsector** makes a 90 mean the same thing in Laboratori and in
  Tjetër, which is what an analyst comparing tenders needs.

## The blind benchmark, and what it showed

The synthetic data contains **planted anomalies** of six types, about 5% of tenders. Where
they are depends on a secret seed. The list (the "answer key") is in `data/benchmark/`,
which the backend can't see. The order of work was:

1. Build the model and run it.
2. **Freeze** it: `benchmark/freeze.json` records the model version, config, code commit
   and a hash of the scores (committed).
3. Write and commit `benchmark/evaluate.py`. It refuses to run if the scores don't match
   the freeze.
4. Run the evaluation once. Report: [docs/benchmark/risk-model-benchmark.md](../benchmark/risk-model-benchmark.md).

**Results:**
- **Top of the list:** 72% of the top 50 are planted (random would be 5%).
- **Overall:** AUC 0.80.
- **Found well:** rigged single bids, repeated negotiated procedures, partly split
  purchases.
- **Missed:**
  - bid rotation (no rotation flag yet)
  - repeat winners (the flag fires, but one flag isn't enough to reach the top)
  - "upheld appeal, same winner" (our appeal flag is institution-level and too broad)
- **Honest surprise:** on this data the Isolation Forest is close to random and *lowers*
  the result. Rules alone reach AUC 0.87.

**Blind replication on v2 (29.11.2026).** The same frozen model, unchanged, was run on the
v2 dataset (new secret seed, new anomaly positions). Its outputs were frozen
(`benchmark/freeze_v1_on_v2.json`) before the v2 answer key was read:
- precision@50 78%, AUC 0.76; rules alone 0.83; Isolation Forest alone 0.56
- the same types found and missed as before, so v1's numbers were not one lucky seed
- *fake competition* (new in v2) is left out of the headline, as "detectable by rule, by
  construction"

Report: [docs/benchmark/risk-model-v1-replication-v2.md](../benchmark/risk-model-v1-replication-v2.md).

## Limitations (say these before someone else does)

1. **Synthetic data.** It's calibrated to real statistics, but the anomalies are the ones
   we planted. Good results here don't prove the model works on real tenders.
2. **Not fully blind.** The anomaly *positions* were secret. The *types* were known,
   because the same project wrote the generator.
3. **The subsector accuracy (99%) is circular.** The titles come from templates written
   with the same words as the keyword rules.
4. **Thresholds are defaults, not learned.** Some flags fire very often: bid ≥ 98% of
   ceiling on 30% of tenders, single bidder on 26%. That's realistic, but those flags
   then tell us little.
5. **Isolation Forest** looks at one tender at a time. Patterns spread over many tenders
   (rotation, a buyer–supplier relationship over years) need network features.
6. **The score is a rank.** It always puts someone at 100, even in a clean subsector, so
   read it together with the flags and reasons.
7. **No prices per unit yet.** Inflated unit prices can't be detected without quantities,
   and there are no tender documents in the synthetic data.

## How to change things

- **Thresholds and weights:** `backend/app/risk/config.py`. Any change gives a new
  `model_version` automatically.
- **After a change:** run the model, then `python benchmark/freeze.py data/scores/scores.json`,
  then commit the freeze. Evaluate on a **newly generated dataset with a new secret seed**:
  the current key has been seen, so tuning against it would give optimistic numbers.
- **The final risk model v2 is evaluated on a fresh v3 test set.** Both answer keys (v1
  and v2) have now been read. So the order for v2 is:
  1. Freeze v2.
  2. Generate the v3 dataset with a new secret seed, created at that point.
  3. Evaluate once.

  Develop and tune v2 on v1/v2 data only.
- **Tests:** `backend/tests/test_risk.py` covers each flag, the cap, the normalisation,
  that reasons add up to the score, pooling, determinism and storage.

## Five questions a professor will likely ask

**1. "How do you know the score measures corruption risk at all?"**
We don't claim it measures corruption. It ranks tenders by known *risk indicators*. We
test it the only honest way available without labelled corruption cases. We planted
realistic anomaly patterns at secret positions, froze the model, and only then measured
whether it ranks them high: precision@50 = 72% against 5% at random. On real data, we
would validate against outcomes such as upheld appeals or audit findings.

**2. "Why Isolation Forest and not a supervised classifier?"**
A classifier needs labelled examples of corrupt and clean tenders, and we have none, real
or synthetic, that we could use without leaking the answer key. Isolation Forest is
unsupervised. Our benchmark shows its limits honestly: here it adds little over the rules,
because the planted patterns span several tenders. So our next step is network features,
not a bigger forest.

**3. "Isn't it circular to test on data you generated yourselves?"**
Partly, yes, and we say so. The *positions* were blind (secret seed, answer key never
mounted where the model runs, freeze before evaluation, git history as proof). The
*types* were known. That's why we report per-type results, report the components
separately, and treat the numbers as a check that the system works end to end, not as
evidence about real-world accuracy.

**4. "What does SHAP actually tell the user, and can it be trusted?"**
For the anomaly part, SHAP splits the forest's output into one contribution per feature.
These add up exactly to that output, so nothing is hidden. We combine them with the flag
weights, so a tender's reasons add up to its score. They explain *the model*, not the
world: "the winner's share pushed this tender up" is true about the model's reasoning,
not proof of wrongdoing.

**5. "Why normalise within the subsector? Doesn't that hide risky subsectors?"**
It makes scores comparable: 90 means "top 10% of its subsector" everywhere, so a
pharmacy tender isn't judged against cleaning contracts. The trade-off is real. A
subsector where *everything* is risky still has only 10% of tenders above 90. That's why
the raw flags stay visible, and why a cross-subsector view (raw score, flag counts) can
show that. We'd add it to the institution leaderboard in Phase 4.
