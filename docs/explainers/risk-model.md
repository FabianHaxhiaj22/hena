# The risk model, explained

*For Avni, who owns the risk model. Plain language first, details after.*

## What it does in one paragraph

For every tender in the database, the model gives a **score from 0 to 100** and a short
list of **reasons**. A high score means "this tender looks unusual in ways that often go
with procurement risk", **not** "this tender is corrupt" (*tregues rreziku, jo provë
korrupsioni*). The score comes from two sources:
- **red flags:** simple, explainable rules
- **an anomaly detector:** an Isolation Forest that notices tenders unlike their peers

In v1 and v2 the 0–100 is a **rank within the tender's subsector**: a score of 95 means
"riskier than 95% of tenders in the same subsector". v3, the app's model, ranks half within
the subsector and half among all tenders, so its 95 means "in the top 5% of the whole
list" ([below](#risk-model-v3)).

**Three versions.** The step-by-step below is **v1**, the first model, frozen and evaluated
twice. **v2** (the previous app model) builds on it with graded repeat-winner evidence, a
tender-level appeal flag and three network signals, and uses the Isolation Forest only as
a small secondary signal: see [Risk model v2](#risk-model-v2). **v3** (the app's model
since the v4 evaluation) redesigns bid rotation, lets independent kinds of evidence corroborate each other and
combines the overall rank with the subsector rank: see [Risk model v3](#risk-model-v3).
v1 and v2 stay in the code unchanged and still reproduce their frozen outputs, so all three
can be compared on the same fresh data. The tender search and "Eksploro modelin" can switch
between v3 and v2; every other page shows v3 ([v3 in the app](#v3-in-the-app)).

## How it works, step by step

Code: `backend/app/risk/`. Run v1 with
`docker compose exec backend python -m app.risk.run --model v1 --export /data/scores/scores.json`.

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

## Risk model v2

Code: `backend/app/risk/v2/` (config, indicators, score). Run it with
`docker compose exec backend python -m app.risk.run` (v2 is the default; `--model v1`
runs the frozen v1, which stays in `backend/app/risk/*.py` unchanged). Tests:
`backend/tests/test_risk_v2.py`.

### What changed, in one paragraph

v2 keeps v1's six tender-level red flags as they were, and changes or adds five indicators:
- **Repeat winner** is graded: the evidence builds up with the company's share of the
  buyer's tenders and its number of wins there.
- New tender-level **"upheld appeal, same winner"**.
- Three **network signals** from the company graph: **bid rotation**, **shared-owner
  co-bidding** and the buyer's **concentration**.

The indicators are combined as independent pieces of evidence (noisy-OR). The Isolation
Forest stays, but only as a small secondary signal (10%). Every tender still gets
SHAP-based reasons. The score is still the percentile within the subsector.

### The eleven indicators

Each indicator has a **strength** from 0 to 1 (yes/no flags are 0 or 1) and a **weight**:
how much it adds at full strength when it is the only one.

| Indicator | Fires when | Strength | Weight |
|---|---|---|---|
| `single_bidder` | 1 bid (v1) | 0/1 | 0.30 |
| `high_bid_ratio` | winning bid ≥ 98% of the ceiling (v1) | 0/1 | 0.25 |
| `short_deadline` | < 50% of the procedure's median deadline (v1) | 0/1 | 0.20 |
| `non_open_procedure` | negotiated without notice / request for proposals (v1) | 0/1 | 0.20 |
| `split_purchase` | small-value cluster just under the threshold (v1) | 0/1 | 0.35 |
| `upheld_appeal_institution` | the institution had an upheld KPP appeal in the year **before** the tender | 0/1 | 0.20 |
| `repeat_winner` | the winner holds more than 21% of the buyer's tenders in this subsector, with ≥ 2 wins | share part × count part | 0.50 |
| `upheld_appeal_same_winner` | this tender has an upheld KPP appeal, and the contract still went to a company other than the complainant | 0/1 | 0.40 |
| `bid_rotation` | the winner is in a flagged rotation pair at this buyer ([graph 1.2](graph.md#rotation-in-graph-12-a-team-decision)) | the pair's score, (1 − p_chance) × turn-taking | 0.40 |
| `shared_owner_cobid` | two bidders of this tender share an owner (sister companies) | 0/1 | 0.40 |
| `buyer_concentration` | the buyer (≥ 10 tenders) spends in a highly concentrated way, and the winner is one of its top 3 suppliers | rises from normalised HHI 0.25 to 1 | 0.15 |

**Repeat winner, step by step.** For a company at one buyer in one subsector:
- **share part:** 0 at a 21% share, rising linearly to 1 at 64%
- **count part:** 1 − exp(−(wins − 1) / 2). One win is no repetition (0), four wins give
  0.78, seven wins 0.95.
- **strength** = share part × count part

Examples: 4 of 8 tenders (v1's own threshold) gives 0.52, so a contribution of 0.26
(v1 gave a flat 0.30). 10 of 10 gives 0.99. 2 of 2 gives 0.39. 3 of 15 (20%) gives 0.

**Buyer concentration, step by step.**
- HHI is computed by value, as on the network page.
- It is normalised for the buyer's number of tenders n: (HHI − 1/n) / (1 − 1/n). A buyer
  with few tenders isn't concentrated just for being small.
- It only counts for tenders won by one of the buyer's top 3 suppliers, the companies
  its spending is concentrated on.

**Upheld appeal, same winner.** KPP upheld a complaint about *this* tender (the
procedure had a flaw), and yet the contract went to a company other than the one that
complained: the challenged award stood. When the complainant itself won in the end, the
remedy worked and nothing fires. The institution-level flag now only counts the year
*before*, so the same appeal isn't counted twice.

### How the score is put together

1. **Rule component** = 1 − Π (1 − weight × strength), over the eleven indicators
   (noisy-OR).
   - One indicator alone adds exactly its weight × strength.
   - Each further indicator covers part of the remaining distance to 1. More evidence
     always ranks higher, with diminishing returns, and the component never reaches 1.
2. **Anomaly component:** the Isolation Forest exactly as in v1 (same six features,
   groups and settings).
3. **raw = 0.90 × rule + 0.10 × anomaly**, and the score is the percentile of raw within
   the subsector, as in v1.
4. **Reasons.**
   - raw splits *exactly* into one part per indicator (in proportion to −log(1 − weight ×
     strength), the additive form of the noisy-OR) plus one part per Isolation Forest
     feature (SHAP, as in v1).
   - The four largest parts are stored, plus the largest SHAP part if it isn't among
     them, so **every tender keeps a SHAP reason**.
   - Graded indicators carry their evidence, e.g. "6 nga 8 tenderë (75%)", the
     rotation partner and p, or the HHI.
   - `red_flags` stores all eleven indicators per tender, with strength and evidence.
5. **Fixed row order.** Tenders are sorted by key before scoring. The Isolation Forest's
   subsampling depends on row order, and a database returns rows in no guaranteed order.

### Design choices and where they come from

The brief for v2 named five changes:
- the forest as a tie-breaker or at most 10–15%
- a tender-level appeal flag
- accumulating repeat-winner evidence
- the three network signals
- SHAP reasons kept

Those came from reading the v1 benchmark reports, and they are the *only* things taken
from them. Every number inside v2 comes from one of three places:

- **Real-data aggregates** (`synthetic/calibration.json`, from the real Albanian health
  procurement data). The top supplier's share of a buyer's tenders is 21% at the median
  and 64% at the 95th percentile. These are the repeat-winner anchors. v1's 50% threshold
  happens to be the real 90th percentile.
- **Published standards.**
  - HHI above 0.25 is "highly concentrated" in the US DOJ/FTC merger guidelines (2010).
  - The OECD bid-rigging guidelines list bids from related companies and cover bidding
    as warning signs.
  - Fewer than 10 tenders is too small to judge, the same rule the project's calibration
    uses to suppress small groups.
- **Reasoning about the evidence**, written next to each value in
  `backend/app/risk/v2/config.py`:
  - **Upheld appeal, same winner (0.40):** an official finding about this very tender.
  - **Shared-owner co-bidding (0.40):** register evidence that the competition in this
    tender isn't independent.
  - **Bid rotation (0.40):** a cartel pattern, but statistical, so graded by its
    probability.
  - **Repeat winner (0.50 at full strength):** agrees with v1's 0.30 at v1's own
    threshold and builds up on both sides of it.
  - **Concentration (0.15):** buyer-level context, not about the tender alone, so the
    smallest weight.
  - **Forest weight 0.10:** smaller than what any single full-strength flag adds
    (0.90 × 0.15 = 0.135). The forest reorders tenders with similar rule evidence, but
    can't lift an unflagged tender over a flagged one.
  - **Noisy-OR instead of v1's capped sum:** with eleven indicators a capped sum
    saturates, and every tender at the cap ties at the very top of the list, the part
    an analyst reads first.

**Deliberately not changed:**
- **The thresholds and weights of v1's six kept flags.** The v1 reports show, for
  example, that the high-bid flag fires on 30% of tenders. Lowering its weight because
  of that would be tuning to the reports.
- **The forest's features and settings.**
- **The subsector normalisation.**

**What was looked at during development.** Only v2's own outputs on the v2 dataset,
never an answer key:
- **The bid-rotation rule was fixed once** because of a logic error that made it fire
  on 31% of tenders ([details](graph.md#rotation-in-graph-12-a-team-decision)). After
  the fix it fires on 11%, and nothing was changed after that.
- **v1's forest depends on row order.** Running v1 on SQLite here gives the same flags
  as its frozen outputs but a slightly different anomaly component (up to 0.15 in
  percentile when the rows are reversed). That is why v2 sorts first. v1 itself was not
  changed.
- **How often each indicator fires on the v2 data** (4,415 tenders): repeat winner 524,
  bid rotation 500, upheld appeal at the institution 383, buyer concentration 137,
  upheld appeal with the same winner 29, shared-owner co-bidding 28. The six v1 flags
  fire as in v1.

### How v2 is evaluated

The order is fixed, and the git history shows it:
1. **Freeze v2** on the v2 data (`benchmark/freeze_v2.json`): model version,
   configuration, code commit, scores hash.
2. **Only then generate v3** with a new secret seed (`HENA_SYNTH_SEED_V3`, created at
   that point).
3. **Run both models on v3** and freeze their outputs before the key is read:
   - frozen v2: `benchmark/freeze_v2_on_v3.json`
   - frozen v1: `benchmark/freeze_v1_on_v3.json`, which must equal the first v1 freeze
4. **Evaluate once**, both models side by side: `benchmark/evaluate.py --model v1 …
   --model v2 …`. Fake competition is listed separately: v2 has the shared-owner input,
   so it finds that type by construction.

### Result on v3 (29.11.2026)

Done in that order: v2 frozen (`1b9a2b5`), seed and v3 created after it, both outputs
frozen (`68c3c8e`), key read once by `evaluate.py`. Neither model was changed afterwards.
Report: [docs/benchmark/risk-model-v2-evaluation-v3.md](../benchmark/risk-model-v2-evaluation-v3.md).
4,388 headline tenders, 214 planted (4.9%); fake competition (28) outside the headline.

| | v1 | v2 |
|---|---|---|
| Precision@50 | 68% | **58%** |
| Precision@214 | 35% | 40% |
| Recall top 10% | 44% | 53% |
| AUC | 0.82 | 0.89 |

- **Better overall, worse at the very top.** v2 ranks planted tenders higher across the
  list, but fewer of its top 50 are planted.
- **Gains:** repeat winner (AUC 0.76 → 0.86), upheld appeal with the same winner
  (0.69 → 0.90), split purchases (0.80 → 0.87).
- **Bid rotation was not found.** The rotation indicator fired on **none** of the 16 planted
  rotation tenders (it fires on 11% of all tenders), AUC 0.60.
- **The rule component alone is much stronger than the score** (v2: AUC 0.94,
  precision@214 60%). The ranking within the subsector costs much of that.
- **Fake competition** (separate): v2 fires on all 28, median rank 21%; v1 has no input.

v3's key has now been seen too: any change made because of these numbers needs a new
test set.

### v2 limitations

1. **Weights are reasoned, not learned.** Without labelled real cases there is nothing to
   learn them from. Learning them from the planted anomalies would teach the model the
   generator.
2. **Noisy-OR assumes independent evidence.** Some indicators go together:
   - single bidder and bid close to the ceiling
   - repeat winner and buyer concentration (both reward a dominant supplier)

   Such pairs are counted partly twice.
3. **The repeat-winner anchors are buyer-level real statistics**, applied per buyer and
   subsector. Within a subsector, shares are naturally a bit higher, so the indicator
   fires somewhat more easily than the real percentiles suggest.
4. **Shared-owner co-bidding finds the planted fake competition by construction**
   (synthetic data). It is reported separately, never in the headline.
5. **Bid rotation inherits the graph's limits:** the independence assumption, one-way
   cover bids only, and weaker evidence in small cells ([graph limitations](graph.md#limitations-say-these-before-someone-else-does)).
6. **Same generator, same designers.** v3 has new positions but the same anomaly types,
   and the person who chose v2's indicators knew which types are planted.

## Risk model v3

Code: `backend/app/risk/v3/` (config, indicators, score) and `backend/app/graph/turns.py`
(graph 1.3). Run it with
`docker compose exec backend python -m app.risk.run --model v3 [--export …]`. Tests:
`backend/tests/test_risk_v3.py`, `backend/tests/test_graph_turns.py`.

v3 is a **new version next to v1 and v2**. v1 (`backend/app/risk/*.py`) and v2
(`backend/app/risk/v2/`) are unchanged and still give their frozen outputs (see
[How v3 is evaluated](#how-v3-is-evaluated)). v3's scores are stored next to v2's. When v3 was first stored the app still showed v2,
with v3 behind a switch on the tender search; since the blind evaluation on v4 **v3 is the
app's model** and v2 is the one behind the switch ([below](#v3-in-the-app)).

### What changed, and why

The blind evaluation of v2 on the v3 test set showed three weaknesses. v3 changes exactly
those three things and keeps everything else from v2: the ten other indicators with
their thresholds and weights, the Isolation Forest at 10%, and the SHAP reasons.

**1. Bid rotation: graph 1.3 instead of graph 1.2.**
- *The weakness:* the rotation indicator fired on 11% of all tenders and on none of the
  16 planted rotations.
- *The change:* a new test of a **small group taking turns at one buyer**: turns beyond
  chance, the group's share of its market, cover bids as supporting evidence, and a 1%
  error rate per buyer market after correcting for every group tested. It is built on how
  real rotation cartels work. Full design and reasons:
  [graph explainer, Rotation in graph 1.3](graph.md#rotation-in-graph-13-turn-taking-of-a-small-group).
- *Weight:* 0.50 at full strength (v2: 0.40), the same as the strongest v2 indicator.
  Graph 1.3 only fires when the pattern survives that strict test, and bid rotation is a
  cartel offence in its own right (the first form of bid rigging the OECD guidelines
  list). At the threshold (strength 0.5) it adds 0.25, less than one full v1 red flag.

**2. The score combines the overall risk level with the comparison inside the subsector.**
- *The weakness:* ranking only within the subsector cost accuracy. The rule component
  alone reached AUC 0.94, the final score 0.89.
- *Why that happens:* the tender list, the CSV export and every analyst read **one list
  across all subsectors**. A percentile within the subsector puts the best tender of a
  small, quiet subsector at 100 even when its evidence is weak, above a Tjetër tender with
  far more evidence that only ranks 97th in its crowded subsector. Percentiles from
  different subsectors are put in one list as if they meant the same thing, and they
  don't.
- *Why not drop the subsector view:* markets differ. Single bidding is normal in a
  specialised equipment market with three suppliers, and rare in office supplies. The
  subsector rank says how *unusual* the evidence is *in its market*, which is what v1 and
  v2 were built for and is worth keeping.
- *The change:* score = percentile, among all tenders, of
  ½ × (rank of raw among all tenders) + ½ × (rank of raw within the subsector). Both views
  count, and the final score is again a percentile, so **90 still means "the top 10%"**,
  now of the whole list.
- *Why equal halves:* there are no labels to say which view matters more. Equal weights
  are the standard, robust choice for combining standardised measures without a criterion
  to fit (Dawes 1979, *The robust beauty of improper linear models*; Wainer 1976).

**3. Strong combinations of independent indicators count more.**
- *The weakness:* the top of the list got worse (precision@50 58%, v1 68%).
- *The domain reason:* each red flag on its own has common innocent explanations. A single
  bid is normal in a niche market, a bid at the ceiling follows from it, and a buyer can
  have a favourite supplier for good reasons. A scheme to steer a contract usually needs
  **several manipulations at once**: restrict competition, *and* keep the price up, *and*
  favour the same supplier. Honest explanations for different mechanisms are unrelated,
  so seeing evidence from **two different mechanisms** in one tender is more telling than
  the sum of the parts. The research composite indices count flags across mechanisms for
  the same reason (Fazekas, Tóth & King 2016, *An objective corruption risk index using
  public procurement data*).
- *What was wrong in v2:* the noisy-OR treats all eleven indicators alike. Two flags of
  the **same** mechanism (single bidder and bid at the ceiling: v2's own limitations say
  they go together) count as much as two flags of **different** mechanisms.
- *The change:* indicators are grouped into **families** (below). Inside a family they add
  up as in v2. **Every family after the strongest counts double.** Context about the buyer
  never counts as corroboration.

### The families

| Family | Indicators | Why together |
|---|---|---|
| competition | single bidder, bid ≥ 98% of the ceiling, short deadline, non-open procedure | Ways to keep bidders out, and their result: one bid, no price pressure |
| splitting | split purchase | Manipulating the size of the procedure |
| supplier | repeat winner | A buyer–supplier relationship over many tenders |
| collusion | bid rotation, shared-owner co-bidding | Bidders that are not independent of each other |
| appeal | upheld appeal, same winner | An official finding about this tender that did not change the award |
| context *(never corroborates)* | upheld appeal at the institution last year, buyer concentration | About the buyer, shared by all its tenders, so not a second line of evidence about *this* tender |

### How the score is put together

1. **Indicators** exactly as in v2, except bid rotation (graph 1.3). Each has a strength
   from 0 to 1 and a weight.
2. **Evidence per indicator** L = −ln(1 − weight × strength), v2's additive form.
   **Per family**, add them up (that is v2's noisy-OR inside the family).
3. **Corroboration.** Take the tender-level families with evidence, strongest first:
   S = L_context + L₁ + 2 × (L₂ + L₃ + …).
4. **Rule component** = 1 − exp(−S). With one family only, this is exactly v2's rule
   component.
5. **raw** = 0.90 × rule + 0.10 × anomaly (Isolation Forest, as in v2).
6. **Score** = percentile among all tenders of ½ × overall rank + ½ × subsector rank of raw.
7. **Reasons** split raw exactly, as in v2: each indicator gets its share of S (counted
   double when its family corroborates), and the forest's part goes to the SHAP features.
   Every reason now also names its family.

**Worked examples** (rule component; v2 in brackets):

| Tender | v3 | v2 |
|---|---:|---:|
| single bidder + bid at the ceiling (one family) | 0.475 | (0.475) |
| single bidder + bid at the ceiling + short deadline (one family) | 0.580 | (0.580) |
| repeat winner at full strength, nothing else | 0.500 | (0.500) |
| single bidder + split purchase (two families) | **0.682** | (0.545) |
| single bidder + bid at the ceiling + repeat winner 4 of 8 (two families) | **0.805** | (0.680) |
| split purchase + institution appeal last year (context doesn't corroborate) | 0.480 | (0.480) |

**The rule "every further family counts double"** has a concrete meaning: **any two
full-strength yes/no red flags from different tender-level families outrank the strongest
single indicator at full strength** (repeat winner, 0.50). A test checks every such pair.
The factor 2 itself cannot be estimated without labelled cases, so it is the simplest
round value that has this meaning.

### Design choices and where they come from

- **The brief** named the three fixes above. They came from the per-type aggregate
  findings in `docs/benchmark/` (the reports of v1 and v2). Nothing else from those reports
  was used, and no answer key was opened.
- **Every value** in `backend/app/risk/v3/config.py` and `TurnTakingThresholds` has its
  domain reason written next to it. None was tuned against the v3 test set or any answer
  key.
- **Deliberately not changed:** the ten other indicators, their thresholds and weights,
  the forest's features, settings and 10% weight, and the reasons format. Fewer changes
  make the comparison with v2 easier to read.

**What was looked at during development.** No answer key, and no v3 output on the v3 test
set before the freeze. Two things were looked at:
- **A development dataset with a public seed** (`hena-v3-dev-public-seed`, answer key
  never opened), to see whether graph 1.3 runs and how often it fires. The first version
  fired on nothing, and two definition errors were fixed (graph explainer:
  [What changed during development](graph.md#what-changed-during-development-with-the-output-in-view-no-labels)).
  After that it still fires on **none** of the development tenders, and nothing was
  changed.
- **On the same data:** 307 tenders had evidence from two tender-level families and 28 from
  three, out of 4,422.

### How v3 is evaluated

The order is fixed, and the git history shows it:
1. **Freeze v3** (`benchmark/freeze_v3.json`): model version, configuration, code commit,
   scores hash. Committed.
2. **Only then generate v4** with a new secret seed (`HENA_SYNTH_SEED_V4`, only in `.env`).
3. **Run v1, v2 and v3 on v4** in a separate database, and freeze all three outputs before
   the key is read. `freeze.py --expect-model` refuses unless each model's version and
   configuration equal its earlier freeze (`freeze.json`, `freeze_v2.json`,
   `freeze_v3.json`).
4. **Evaluate once**, all three side by side. Fake competition stays in its own section.

**v1 and v2 still reproduce their frozen outputs.** Before the freeze, v1 and v2 were run
again on the v3 test set in a fresh database. `benchmark/reproduce.py` checks that every
tender's score and components equal the frozen exports. Result: **reproduced exactly**
for both (4,416 tenders, every field equal). On v4, `freeze.py --expect-model` confirmed
that v1's and v2's versions and configurations equal their first freezes.

### Result on v4 (07.12.2026)

Done in that order: v3 frozen (`2ced18d`), seed and v4 created after it, all three outputs
frozen (`351001e`), key read once by `evaluate.py`. No model was changed afterwards.
Report: [docs/benchmark/risk-model-v3-evaluation-v4.md](../benchmark/risk-model-v3-evaluation-v4.md).
4,391 headline tenders, 243 planted (5.5%); fake competition (26) outside the headline.

| | v1 | v2 | v3 |
|---|---:|---:|---:|
| AUC | 0.791 | 0.873 | **0.914** |
| Precision@50 | 66% | 64% | **82%** |
| Precision@100 | 51% | 56% | **71%** |
| Precision@243 | 31% | 35% | **51%** |
| Recall in the top 10% | 44% | 47% | **64%** |

Per anomaly type (recall in the top 10%, AUC):

| Type | Tenders | v1 | v2 | v3 |
|---|---:|---|---|---|
| bid rotation | 26 | 15%, 0.59 | 4%, 0.57 | **27%, 0.66** |
| negotiated procedure abuse | 20 | 75%, 0.92 | 70%, 0.92 | **80%, 0.96** |
| repeat winner | 95 | 30%, 0.73 | 35%, 0.85 | **51%, 0.89** |
| rigged single bid | 39 | **100%, 0.99** | 92%, 0.97 | 87%, 0.96 |
| split purchase | 53 | 32%, 0.77 | 51%, 0.90 | **87%, 0.96** |
| upheld appeal, same winner | 10 | 40%, 0.69 | 40%, 0.89 | **50%, 0.90** |
| *fake competition (separate)* | 26 | 8%, 0.44 | 42%, 0.87 | 42%, 0.88 |

- **All three fixes worked in the direction intended**, and the top of the list is the
  clearest gain (precision@50 82%).
- **Rotation:** graph 1.3 fired on **6 tenders in the whole dataset, all 6 planted
  rotations**. Graph 1.2 fired on 103 and caught none. But 20 of the 26 planted rotation
  tenders are still missed.
- **Overall plus subsector:** the score is now close to the rule component alone (AUC
  0.914 vs 0.934; v2: 0.873 vs 0.918).
- **What got worse: rigged single bids** (top 10%: 92% in v2, 87% in v3; v1 had 100%).
  Their evidence lies in one family, and v3 counts a second family double, so some tenders
  with two kinds of evidence now rank above them. That is the trade-off of the
  corroboration rule.

v4's key has now been seen too: any change made because of these numbers needs a v5 test
set.

### v3 in the app

- **Stored next to v2.** `python -m app.risk.run --model v3` writes its own `risk_scores`
  and `red_flags` rows (version `risk-3.0-…`). A v1 or v2 run keeps them, a v3 run
  replaces only them, and v3 does not touch `subsector_labels`.
- **v3 is the app's default** (since the blind evaluation on v4). `risk_version(db)` in
  `backend/app/explore/levels.py` returns the latest v3 version when v3 scores are stored,
  otherwise the latest v2: a database without a v3 run keeps working on v2.
- **Every page that shows risk reads v3:** the dashboard, the tender search, the tender
  page and its reasons, "Ma shpjego", profiles, institutions and trends, the network
  signals, the dossier PDF and analyst feedback (including *near the threshold*). The
  tender page and the dossier say which model the score is from.
- **Bid rotation follows the model.** With v3 it is graph 1.3's turn-taking groups, read
  back from v3's stored `bid_rotation` flags (`backend/app/explore/rotation.py`, nothing new
  is computed): on the tender page, the company and institution pages, and the network page
  (its rotation table, the red rings and the side panel; `GET /api/network/rotation-groups`).
  On the dev data that is one group of two companies at one hospital, 11 tenders. Graph
  1.2's pairs (fired on 479 tenders with v2) are shown only when the app runs on v2.
- **The tender search can switch to v2**, *Modeli i rrezikut që rendit listën*:
  **v3 (modeli i aplikacionit)** or **v2 (modeli i mëparshëm)**. It is kept in the URL
  (`/tenderet?model=v2`), the CSV export follows it, and it is not counted as a filter.
- **"Eksploro modelin" explores v3** by default, with a switch to v2 (`/eksploro?model=v2`).
  It recomputes either model from its own stored values
  ([What-if exploration](#what-if-exploration-eksploro-modelin)).
- API: `GET /api/tenders?model=v2`, `GET /api/tenders/export.csv?model=v2`, and
  `GET /api/risk/meta` lists both models with their stored versions and `default_model`.

### v3 limitations

1. **Everything in v2's list still applies**: weights reasoned, not learned; the same
   generator and designers; fake competition found by construction.
2. **Independence inside the families is assumed away, not measured.** The families come
   from reasoning about mechanisms. Some cross-family pairs may still go together in real
   data (a captured buyer may also write short deadlines), and then corroboration counts
   them partly twice.
3. **The corroboration factor (2) is a round value**, chosen for its meaning (any two
   full-strength flags of different families outrank the strongest single indicator), not
   estimated. Its cost shows: rigged single bids, whose evidence is all in one family,
   rank lower than in v1.
4. **The score is still a rank.** Half of it is now the rank among all tenders, so 90 means
   "top 10% of the whole list", not "top 10% of the subsector" as in v2. The two models'
   numbers are not directly comparable, and the switch says so.
5. **Graph 1.3 is strict on purpose** and misses small, block-wise or irregular rotations
   ([graph limitations](graph.md#graph-13-limitations)). It found 6 of 26 planted
   rotation tenders.
6. **The fixes were chosen from v2's per-type results** on v3. The v4 test was blind for
   positions, but the targeted types were the ones known to be weak.

### Five questions a professor will likely ask about v3

**1. "You changed the model after seeing v2's benchmark. Isn't v3 just fitted to the
test set?"**
The three changes came from v2's *per-type aggregate* results (rotation not found, the
subsector rank cost accuracy, a weaker top of the list), which are public in the repo. No
answer key was opened, and no value was tuned against the v3 data: every threshold and
weight has a domain reason written next to it, before the freeze. Then v3 was frozen and
committed, and *only after that* a v4 test set was generated with a new secret seed, and
v1, v2 and v3 were evaluated on it once. The git history shows this order. What remains is
that we knew *which types* were weak. That is why we report per type, show where v3 got
worse (rigged single bids), and say that v4's key is now spent.

**2. "Why should two red flags from different families count more than their sum? Isn't
that double counting?"**
It's the opposite of double counting. Indicators of the *same* mechanism (a single bid and
a bid at the ceiling) share one innocent explanation, so v3 adds them as v2 did. Evidence
from *different* mechanisms needs two unrelated innocent explanations at once, while a
scheme to steer a contract usually manipulates several things together. That's why
composite corruption-risk indices count flags across mechanisms (Fazekas et al. 2016). The
factor 2 isn't estimated, since we have no labelled cases. It has a stated meaning: any two
full-strength flags from different families outrank the strongest single indicator. The
cost is visible in the results: rigged single bids, with all their evidence in one family,
rank a bit lower than before.

**3. "How do you know graph 1.3 isn't just flagging companies that happen to alternate?"**
It asks how likely the observed number of winner changes is if the same wins came in
random order, exactly (by counting all orders). It requires the group to hold at least
half of the tenders it bids on, and it corrects for every group tested at the buyer
(Bonferroni) at a 1% error rate. Cover bids can lower the probability, but only as support:
without turn-taking, nothing fires. On the v4 test set it fired on 6 tenders and all 6
were planted rotations. Honest alternation still exists, for example a buyer ordering
different products from specialised suppliers in a fixed cycle. That's why the flag is a
*tregues rreziku* with its evidence shown (turns, covers, p), and why bid prices are the
next step.

**4. "Why combine the overall rank and the subsector rank 50/50?"**
Because the list is read across all subsectors, a percentile within the subsector alone
makes the best tender of a quiet subsector look as risky as the best of a crowded one,
whatever their evidence. But markets differ, so "unusual for its market" is still worth
keeping. We have no labels to say which view matters more, and equal weights are the
standard robust choice when there is no criterion to fit (Dawes 1979). The result: the
score now loses little against the rule component alone (AUC 0.914 vs 0.934), where v2
lost more (0.873 vs 0.918).

**5. "v3 is better on the benchmark. Why wasn't it the app's default right away?"**
Because one blind test on our own generator is not enough on its own to replace the model
analysts already use, and v3 has a known cost (rigged single bids). So v3 was first stored
next to v2 and shown only through the tender search's switch, labelled "në provë". Making
it the default was then a team decision, taken after reviewing the v4 results and the
per-type costs, not something the benchmark decided by itself. v2 stays one click away on
the tender search, and the methodology page lists v3's limitations next to its results.

## What-if exploration ("Eksploro modelin")

Page `/eksploro`. It explores **v3, the app's model**, by default; a small switch (as on the
tender search) explores **v2** instead (`/eksploro?model=v2`). Code:
`backend/app/whatif/engine.py`, `backend/app/routers/whatif.py`,
`frontend/src/pages/WhatIfPage.tsx`. Tests: `backend/tests/test_whatif.py`,
`frontend/src/pages/WhatIfPage.test.tsx`, `frontend/src/lib/whatif.test.ts`.

### What it is

A page where a user moves sliders and sees the tender ranking change at once. For **v3**:
- the **weight** of each of the eleven indicators (0–1), each labelled with its family
- the **threshold** of each indicator that has one (all but `non_open_procedure`, which is
  the procedure type)
- the **corroboration factor**: how much evidence from each further family counts, shown
  as ×1 to ×4 (v3: ×2, "counts double"; ×1 means the families simply add up, as in v2)
- the **balance between the overall rank and the rank within the subsector** (v3: 50/50;
  0% overall is the subsector rank alone, v2's approach)
- the **Isolation Forest weight** (v3: 0.10; the rules get the rest)

For **v2** the same, without the corroboration and the balance (v2 has neither).

It shows which tenders entered or left the top 50 and how far each one moved, a slope chart
from the frozen rank to the new rank, how many tenders cross the "i lartë" line (90), and
the Spearman correlation between the whole new ranking and the frozen one. Presets compare
quickly. For v3:
- **Modeli v3 (i ngrirë):** the stored v3 ranking
- **Vetëm rregullat:** forest weight 0
- **Pa rrjetin:** the three network signals (bid rotation, shared owner, buyer
  concentration) at weight 0
- **Vetëm brenda nënsektorit:** overall weight 0, so a tender is compared only with its own
  subsector, as v2 does; everything else stays v3

For v2: Modeli v2 (i ngrirë), Vetëm rregullat, Pa rrjetin.

**It is exploration only.**
- The frozen scores never change. Every other page, the CSV export and the PDF dossier keep
  showing v3.
- Nothing is written to the database. A test compares `risk_scores` and `red_flags` row by
  row before and after a series of what-if requests on both models.
- The page says so in its kicker, a note, a sticky bar ("Eksplorim, nuk ruhet") and a
  label on the results. **Kthehu te v3** (or **Kthehu te v2**) resets everything, and each
  knob also has a "si v3" link of its own.
- It never reads an answer key, so it can't say which setting is *better*, only how much
  the ranking *changes*.

### How it works (and why it is instant)

1. **Load once per model.** The engine reads what the model's run stored: for every
   tender, each indicator's observed value and threshold (`red_flags`), the subsector and
   the two components (`risk_scores`). That is about 0.4 s for 4,416 tenders. Each model
   is cached until a new run of it is stored (the cache key is the row count, the last row
   id and the last time).
2. **Recompute the strengths** under the new thresholds with the model's own formulas,
   applied to the stored observed values. For example, `high_bid_ratio` is "stored ratio ≥
   new threshold", and `repeat_winner` uses the stored share and the cell size. v3's ten
   other indicators are v2's own code with v2's thresholds, so they share these formulas.
   v3's bid rotation is graph 1.3's own `strength(p, alpha)` on the stored p.
3. **Combine exactly as the model does.**
   - **v3:** v3's own `rule_component` (families, every further family × (1 + corroboration),
     context never corroborating) with the new weights, then raw = (1 − a) × rule +
     a × anomaly, then v3's own `combined_score` with the new balance.
   - **v2:** v2's own `rule_component` (noisy-OR) and `normalize_within` (percentile in the
     subsector).

   The anomaly component is the **stored** one: the forest's input is the six tender
   features, which don't depend on any weight or threshold, so retraining would give the
   same numbers.
4. **Rank** by score, ties by tender key, as the tender list does.

One request takes about 20 ms on the server. The page waits 120 ms after the last slider
move before it asks, keeps the previous result on screen meanwhile, and caches each
setting it has seen. Moving a slider back to a value already seen answers from that cache.

**How we know it is right.**
- With the frozen settings, the full recomputation gives the stored scores **bit for bit**,
  for both models. On the app's data: v3, 0 of 4,416 scores differ and the largest
  rule-component difference is 0.0; v2, 0 of 4,416. Every indicator fires on exactly the
  same tenders. The test suite checks the same on a dataset generated with a public seed
  (`test_frozen_settings_reproduce_every_stored_score_exactly`, and for v3 the rule
  component itself).
- With other settings (new weights, eight new thresholds including a stricter rotation
  alpha, corroboration 2.5, balance 0.2, forest weight 0.3), the what-if scores equal
  running v3 itself with that configuration. Four more corroboration and balance pairs and
  three repeat-winner floors are checked the same way, and the same for v2.

**Thresholds that can only be made stricter.** The run does not store what a looser one
would need:
- **Bid rotation, v3** (p ≤ 0.01 at most). Groups that graph 1.3 did not flag are not
  stored. The stored p is the tender's strongest flagged group, which is always the
  smallest-p group (the strength only falls as p grows), so a stricter alpha is **exact**:
  a test runs graph 1.3 with alpha 0.005 and 0.001 and gets the same strengths. On the app's
  data one group fires (11 tenders, p = 0.0051), so at 0.005 or below it disappears.
- **Bid rotation, v2** (p ≤ 0.25 at most). Pairs the graph did not flag are not stored. A
  tender keeps its strongest flagged pair and loses the signal if that pair's p is above
  the new limit. If a weaker pair of the same tender would still pass, the page
  undercounts slightly.
- **Buyer concentration** (HHI floor 0.25 at least, both models). Below 0.25 the run does
  not store whether the winner is one of the buyer's top three suppliers. Above it the
  result is exact.

Each of these sliders says so in one line under it. The repeat-winner threshold is the
share where the evidence *starts* (21%). Full evidence stays at 64%. Fixed parts that have
no slider: the split-purchase value band and the 30-day window, the appeal window, the
procedure list, the families themselves, graph 1.3's other conditions and the forest.

### What the presets show on the app's data

| Model | Preset | Entered / left the top 50 | Spearman with the frozen model | Tenders ≥ 90 |
|---|---|---:|---:|---:|
| v3 | Vetëm rregullat | 7 / 7 | 0.94 | 421 (v3: 444) |
| v3 | Pa rrjetin | 2 / 2 | 0.99 | 444 |
| v3 | Vetëm brenda nënsektorit | 16 / 16 | 0.99 | 444 |
| v2 | Vetëm rregullat | 19 / 19 | 0.95 | 419 (v2: 447) |
| v2 | Pa rrjetin | 11 / 11 | 0.95 | 447 |

- **The forest matters less at v3's top** (7 changes, v2: 19). v3's score is half the rank
  among all tenders, where many more tenders have different rule evidence, so fewer ties
  are left for the forest to break.
- **The subsector rank alone moves 16 of the top 50**: the small, quiet subsectors' best
  tenders come back up, as in v2. The number of tenders ≥ 90 stays 444, because v3's score
  is a percentile of the whole list whatever the balance; only who is in that 10% changes.
- **Corroboration** (not a preset): ×1 (simple adding, as v2) changes 22 of the top 50,
  ×4 changes 11. The whole ranking hardly moves (Spearman ≥ 0.999): the factor matters at
  the top, where tenders with two kinds of evidence sit.
- **Without the network signals** only 2 change: on the dev data graph 1.3 fires on one
  group (11 tenders), and shared owners and buyer concentration are small weights.

### Three questions a professor will likely ask

**1. "Can't a user just tune the sliders until the model says what they want?"**
They can explore, but nothing they do counts as a result. The page never stores a setting
or a score, and the app, the exports and the dossiers keep the frozen v3. The page reads no
answer key, so it can't be used to tune for the benchmark either. If the team wanted to
adopt a new setting, the rule from [How to change things](#how-to-change-things) applies:
change `config.py`, freeze, and evaluate once on a **new** dataset with a new secret seed
(v5, since v4's key is spent). Picking a corroboration factor because it moves a known
tender up would be tuning to the data, and the page is labelled as exploration precisely
so that nobody mistakes it for a model.

**2. "How can it be instant without retraining the Isolation Forest or re-running the
graph? Is it really the same as running the model?"**
The forest's inputs are six tender features (bid ratio, bids, deadline, value and the two
winner shares). None of them depends on a weight, a threshold, the corroboration or the
balance, so a retrained forest would give the same anomaly component. We reuse the stored
one and only change its weight. The indicators are recomputed from their stored observed
values with the model's own formulas, and combined with the model's own code (v3's family
rule and combined score). The tests check this: with the frozen settings we get every
stored score exactly, and with changed settings we get exactly what v3 (or v2) gives when
run with that configuration. Where a looser threshold would need the graph re-run, the
slider only goes stricter and says so.

**3. "What does it tell you about v3?"**
How *sensitive* the ranking is to each design choice, not how *good* it is. The three
changes v3 made can be undone one at a time: corroboration ×1 (changes 22 of the top 50),
the subsector rank alone (16), and v2's rotation test is on the v2 side of the switch. The
whole ranking stays highly correlated with v3 (Spearman 0.93 or more for every preset), so
the broad ordering is stable and the choices mostly matter at the top, the part an analyst
reads first. Whether a choice finds more planted anomalies is a separate question. It is
answered by the frozen benchmark on v4, never by this page.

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

- **Thresholds and weights:** v1 in `backend/app/risk/config.py` and v2 in
  `backend/app/risk/v2/config.py` (both frozen: don't change them), v3 in
  `backend/app/risk/v3/config.py` and, for its rotation test, `TurnTakingThresholds` in
  `backend/app/graph/config.py` (frozen too, since its v4 evaluation). Any change gives a
  new `model_version` automatically. v2's version also changes with `GRAPH_CODE_VERSION`
  (graph 1.2), v3's with graph 1.2 and graph 1.3 (`ROTATION_CODE_VERSION`). Never bump
  `GRAPH_CODE_VERSION` for a v3 change: it would change v2's version.
- **Check that a frozen model still reproduces:** run it with `--export`, then
  `python benchmark/reproduce.py <new export> <frozen export> <its freeze>`.
- **After a change:** run the model with `--export`, then
  `python benchmark/freeze.py <scores> --out benchmark/<freeze>.json`, then commit the
  freeze. freeze.py refuses while `backend/app/risk` or `backend/app/graph` has
  uncommitted changes. Evaluate on a **newly generated dataset with a new secret seed**:
  every key read so far (v1, v2, v3 after the v2 evaluation, and v4 after the v3
  evaluation) has been seen, so tuning against it would give optimistic numbers. The next
  test set is v5.
- **Tests:**
  - `backend/tests/test_risk.py` (v1): each flag, the cap, the normalisation, that
    reasons add up to the score, pooling, determinism and storage
  - `backend/tests/test_risk_v2.py` (v2):
    - that v1's version is unchanged
    - the forest's bound
    - each new indicator, by hand
    - the noisy-OR and its exact split
    - a SHAP reason for every tender
    - independence from row order
    - storage
  - `backend/tests/test_risk_v3.py` (v3): that v1's and v2's versions are the frozen ones,
    the families, corroboration by hand (one family = v2, a second family counts double,
    context never does, any two flags of different families outrank the strongest single
    one), the combined score, the rotation indicator, storage next to v2, row order
  - `backend/tests/test_graph_turns.py` (graph 1.3): the exact turn probabilities against
    brute force and an independent formula, cover bids, Fisher's method, the strength, and
    each rule of the test on small hand-made buyers

## Five questions a professor will likely ask

**1. "How do you know the score measures corruption risk at all?"**
We don't claim it measures corruption. It ranks tenders by known *risk indicators*. We
test it the only honest way available without labelled corruption cases. We planted
realistic anomaly patterns at secret positions, froze the model, and only then measured
whether it ranks them high. v1's first benchmark: precision@50 = 72% against 5% at random;
v3, the app's model, on the latest blind test set (v4): 82% against 5.5%. On real data, we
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
show that. We'd add it to the institution leaderboard in Phase 4. *(v3 does this in the
score itself: half of it is the rank among all tenders. See
[Risk model v3](#risk-model-v3).)*
