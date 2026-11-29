# The company graph, explained

*For Fabian, who owns the graph analysis. Plain language first, details after.*

## What it does in one paragraph

The graph looks at **who wins from whom**. It draws every institution and every company
that won a tender as a dot. A line joins an institution and a company when that company
won at least one of its tenders. From this picture it computes four things:

- **groups** (communities) of buyers and suppliers that mostly deal with each other
- **concentration**: how much of each institution's money goes to its top suppliers
- **possible bid rotation**: pairs of companies that take turns winning at the same
  buyer but never bid against each other
- **shared owners** (*pronar i përbashkët*): sister companies, and tenders where sister
  companies bid against each other

The results are stored as **network signals** per tender, company and institution, in
their own tables. They **do not change the v1 risk score**. Risk model v2 uses three of
them as inputs (bid rotation, shared-owner co-bidding, buyer concentration), recomputed
with this same code ([risk-model explainer](risk-model.md#risk-model-v2)). Like everything in Hëna, a signal is a *tregues rreziku*, not proof
(*Rezultati tregon sinjale rreziku, jo provë korrupsioni*).

## How it works, step by step

Code: `backend/app/graph/`. Run it after loading the synthetic data:

```sh
docker compose exec backend python -m app.graph.run
```

1. **Load** (`run.py: load_frames`). Read tenders (buyer, winner, winning bid, date) and
   all bids, losing ones included. The subsector ("market") of each tender comes from
   the same keyword/CPV rules as the risk model (`app.risk.subsector.classify`). The v1
   tables (`red_flags`, `risk_scores`) are not read.
2. **Build the network** (`network.py`). It is **bipartite**: lines only go between an
   institution and a company, never institution–institution or company–company. Each
   line has two weights: `wins` (how many tenders) and `value` (sum of winning bids).
   Companies that never won have no line, so they are not drawn (exception: step 7),
   but their bids still count for the rotation and shared-owner checks.
3. **Find communities** with **Louvain** (`network.py: communities`). Louvain starts with
   every dot in its own group. It then moves dots between groups, and merges groups,
   for as long as that raises **modularity**. Modularity is the share of line weight
   that falls *inside* groups, minus the share you'd expect if the lines were
   shuffled at random. The weight is `wins`, and the seed is fixed (42), so the result
   is repeatable. Community 0 is the largest.
4. **Concentration** (`concentration.py`). For each institution, using the value of the
   tenders it awarded:
   - `top1_share`: share of its spending that went to its biggest supplier
   - `topk_share`: the same for its top 3 suppliers
   - `hhi` (Herfindahl–Hirschman index): add up the squares of all supplier shares.
     1.0 = one supplier gets everything; 0.25 = like four equal suppliers.
   - `effective_suppliers` = 1 / HHI: "it buys as if from this many equal suppliers"
5. **Bid rotation** (`rotation.py`, graph 1.2). The check runs per **cell** = one buyer ×
   one subsector. Take every pair of companies A, B that each won **≥ 2** tenders in the
   cell. Look at the cell's tenders where *both* bid, and at who won each:
   - **cover bids:** one of them always loses to the other (B bids on A's tenders and
     loses, but never beats A). This is the classic companion of bid rotation: the
     designated loser bids too, so the tender looks competitive (OECD, *Guidelines for
     Fighting Bid Rigging in Public Procurement*, 2009). Cover bids count *for* rotation.
   - **contested:** each of them beats the other at least once. That is genuine
     competition, and it counts *against* rotation.
   - **neutral:** a third company won. Neither for nor against; left out of the cell.

   The pair is flagged when all three tests pass:

   | Test | Question | Default |
   |---|---|---|
   | No genuine competition | At this buyer, in how many shared tenders did each beat the other (contested)? | must be 0 |
   | Taking turns | List the cell's tenders won by A or B by date (A B A B …). What share of steps changes the winner? | ≥ 50% |
   | Not chance | If A and B picked their tenders in the cell at random, how likely is it that they'd show no genuine competition? | ≤ 0.25 |

   The "not chance" number (`p_chance`) works like dealing cards and tossing coins. The
   cell has n tenders; A bid on a of them, B on b (cover bids included: they are real
   bids). Deal two random hands of a and b cards from a deck of n. The number of shared
   cards k follows the hypergeometric distribution, H(k) = C(a, k) C(n−a, b−k) / C(n, b).
   If every shared tender were an even contest, all k would go the same way with
   probability q(k) = 2 × 0.5^k (q = 1 for k ≤ 1: one meeting can never show both
   beating each other). So p_chance = Σ_k H(k) × q(k). Examples:
   - 28 tenders, A and B 12 each, never meeting: p_chance = 0.09 → flagged.
   - The same pair, but B also cover-bids on 4 of A's tenders: 0.03, more suspicious.
   - 10 tenders, A 6 and B 4, never meeting: 0.44 → **not** flagged. Two independent
     companies would most likely meet once or twice here, and one or two meetings
     usually go one way, which is "no genuine competition" too. (Graph 1.1 asked only
     "never met?", 0.005, and would have flagged it.)

   `p_no_meeting` = H(0), the chance of never meeting at all, is still stored for
   information. `score` = (1 − p_chance) × turn-taking, from 0 to 1, used to rank pairs. It
   is 0 if they genuinely competed. Every candidate pair is stored, flagged or not, so
   near misses can be inspected. `co_bids_market` (shared tenders at *any* buyer of the
   subsector) is kept for information but is no longer part of the test; see
   [Rotation in graph 1.2](#rotation-in-graph-12-a-team-decision).
6. **Signals and storage** (`signals.py`, `run.py: store`). Five tables, all replaced on
   each run (see [data-model.md](../data-model.md#network-signals-phase-3-migration-0004)):
   - **per tender:** winner's and buyer's community; winner's share of the buyer's
     spending; buyer's top-3 share and HHI; rotation flag, score, partner, evidence
   - **per company:** community, number of buyers, wins, bids, value won, largest share
     held at one buyer, how many different companies it ever bid against, rotation
     pairs
   - **per institution:** concentration (above), community, rotation pairs
   - **rotation pairs** and **run** summary (`network_runs`)
   - **shared owners** (migration 0005): per company, the number of sister companies
     and the number of tenders where it bid together with one; per tender,
     `shared_owner_cobid` and the sister pairs that bid in it

   Each row carries the graph version, e.g. `graph-1.2-0a81b7f064`, a hash of the
   settings in `config.py` and the code version (1.1 added shared owners, 1.2 changed
   the rotation test; migration 0006 adds `contested_bids`, `cover_bids`, `p_chance`).
7. **Layout for the page** (`network.py: layout`). Each community gets a disc sized by its
   number of members. The discs are placed on a spiral, largest in the middle, without
   overlapping. Inside each disc a spring layout (linked dots pull together, all dots
   push apart) arranges the members. Positions are stored, so the page doesn't recompute
   them. A company that never won but has a sister company in the graph is drawn right
   next to that sister, in its community, so the shared-owner line is visible (11 such
   companies in v2).
8. **Shared owners** (`ownership.py`). Two companies are *sisters* when they have at
   least one owner key in common in `company_owner_links`. For every tender, check
   whether two of its bidders are sisters. The owner key is only used for matching: the
   API and the page never show it, only which companies share an owner.

### API and page

All endpoints need a login. They read the latest run.

| Endpoint | Returns |
|---|---|
| `GET /api/network/summary` | version, summary numbers, settings, `owner_data` |
| `GET /api/network/graph` | nodes (with community and position), edges (wins, value), `owner_edges` (sister companies), communities |
| `GET /api/network/companies/{id}` | company signals, top buyers, rotation pairs, `shared_owner_with` (sister companies and the tenders where both bid) |
| `GET /api/network/institutions/{id}` | concentration, top suppliers, flagged rotation pairs |
| `GET /api/network/rotation?flagged_only=true` | rotation pairs: flagged first, then nearest misses |
| `GET /api/network/concentration` | most concentrated institutions (≥ 5 tenders), by HHI |
| `GET /api/network/tenders/{id}` | the network signals of one tender |

The page **Rrjeti** (`/rrjeti`) draws the network with each community in its own colour.
- Clicking a group chip zooms to that cluster and fades the rest.
- Clicking a dot (or finding it with the search box) highlights its lines and opens its
  details on the right.
- Dashed orange lines join companies with a shared owner. In a company's details:
  **"Pronar i përbashkët me: …"** lists the sister companies (click one to jump to it),
  with a warning badge when they bid against each other.
- Under the graph are the rotation table (with *why not* for near misses) and the
  concentration table.

## Shared owners

**v1 data had no owner information** (`company_owner_links` was empty), so the first graph
version showed *"Pa të dhëna për pronarët"* and invented nothing.

**The v2 synthetic dataset has anonymous owners** (`P-0047`-style codes, never names; all
assumptions are in [synthetic-data.md](../synthetic-data.md#company-ownership-v2)).
They are loaded into `company_owner_links`, so the page shows shared-owner links and
company details list sister companies. Run `graph-1.1-1004e5db3c` on v2:

- 572 owner links; **28 sister pairs**, all drawn on the page
- **28 tenders** where sister companies bid against each other

**Careful:** in the v2 generator, sister companies *only* bid against each other in the
planted "fake competition" tenders (legitimate holdings never compete, by assumption).
So this signal finds that anomaly type by construction. It shows that the chain works
(ownership → graph → signal), not that the method is good. The answer key was not read
to check it.

## What it found on the v1 synthetic data (first run)

These are the numbers from the review of the first graph version, on the v1 dataset (now
replaced in the database by v2, see below). Run `graph-1.0-ecaa717a83`, 4,413 tenders:

- **Network:** 408 dots (105 institutions with tenders + 303 companies that won), 2,199
  lines.
- **9 communities**, the largest with 109 members. **Modularity 0.23.** That's
  noticeable but weak structure: groups exist, yet many companies win from buyers
  in other groups, too.
- **Concentration is high.** For the median institution:
  - its biggest supplier gets 58% of its spending
  - its top 3 get 90%
  - HHI is 0.42, i.e. about 2.4 effective suppliers

  The most concentrated (HHI ≈ 0.92) are small buyers with 6–14 tenders. That's partly
  the nature of small buyers. Compare institutions of similar size before reading much
  into it.
- **Bid rotation: 0 pairs flagged** under the defaults. Of 7,473 candidate pairs:
  - 551 never bid against each other in the subsector
  - 376 of those also take turns
  - none of those passes the "not chance" test at p ≤ 0.25

  How the count depends on two settings (a sensitivity check, **not** used to pick the
  defaults):

  | "Never against each other" counted over | p ≤ 0.10 | p ≤ 0.25 (default) | p ≤ 0.50 |
  |---|---|---|---|
  | the whole subsector, all buyers (default) | 0 pairs | 0 pairs | 7 pairs (63 wins) |
  | only the buyer where they take turns | 1 pair (7 wins) | 27 pairs (205 wins) | 240 pairs (1,607 wins) |

  "Wins" adds up both companies' wins in each pair; a tender can be counted in more than one pair.

  The brief says "bid in the same markets but never against each other", so the default
  counts meetings anywhere in the subsector. That is strict. In the big "Tjetër"
  subsector (≈ 3,300 tenders), any two active companies meet sooner or later as losing
  bidders. **Which reading to use is a decision for the team.** Make it before risk
  model v2 is frozen, and not by looking at benchmark results. *(Decided 29.11.2026:
  the buyer, with cover bids; see [Rotation in graph 1.2](#rotation-in-graph-12-a-team-decision).)*

**The v1 risk scores were not changed.** A SHA-256 of all `risk_scores` and `red_flags`
rows was identical before and after the graph run (4,413 scores, 30,891 flags), and a test
checks the same on every CI run.

### On the v2 dataset

Run `graph-1.1-1004e5db3c`, 4,415 tenders, new secret seed:

- 418 dots (107 institutions, 300 companies that won, 11 non-winning companies drawn
  next to a sister), 2,418 win lines, 28 shared-owner lines
- 13 communities, modularity 0.22
- **Bid rotation: 18 pairs flagged (86 tenders)** with the unchanged defaults. This has
  not been compared with anything. Whether these are planted rotations is for the
  risk-model-v2 evaluation to find out, after a freeze.
- **Graph 1.2** (`graph-1.2-0a81b7f064`, rotation judged at the buyer, with cover bids):
  **67 pairs flagged (500 tenders, 11%)** of 7,263 candidates. Nothing else changes
  (communities, concentration and shared owners are computed as before). Not compared
  with any answer key.

### On the v3 test set (in the app now)

Run `graph-1.2-0a81b7f064`, 4,416 tenders, generated after the risk-model v2 freeze:
- 13 communities, modularity 0.22; 36 sister pairs, 28 tenders with sister companies
  bidding against each other
- **Bid rotation: 51 pairs flagged (479 tenders, 11%)** of 9,089 candidates
- In the one blind evaluation of risk model v2 ([report](../benchmark/risk-model-v2-evaluation-v3.md)),
  the rotation flag fired on **none of the 16 planted rotation tenders**. On this data the
  rotation test finds other pairs, not the planted ones. Its settings were not changed
  after seeing that.

## Rotation in graph 1.2: a team decision

**The decision (team, 29.11.2026, on domain grounds, without looking at any benchmark
result).**

1. **Judge "never against each other" at the buyer**, not across the whole subsector.
   - A rotation scheme shares out *one buyer's* contracts. Whether the two companies
     meet at other buyers says nothing about that scheme.
   - The chance test is computed inside the cell (buyer × subsector). Counting the
     meetings over a wider area compared two different populations.
2. **Cover bids don't disqualify a pair; they count as supporting evidence.** Real
   rotation cartels usually *do* bid against each other: the designated loser submits a
   cover bid so the tender looks competitive. "Never meet" misses this classic pattern.
   Only co-bids where both genuinely compete (each sometimes beats the other) count
   against rotation.

**How it was turned into a test** (the "not chance" test had to change with it). The
old test asked "how likely is it that they'd never meet?". With cover bids allowed, the
question becomes "how likely is it that they'd show no genuine competition?", i.e. never
meet, or meet with one always losing. That is `p_chance` above. Cover bids count *for*
rotation in two ways: they never disqualify a pair, and they are counted as real
participation, which makes "no genuine competition" less likely to be chance. The
threshold (≤ 0.25) and the other defaults are unchanged.

**Consequence, said openly.** The new criterion is broader than "never met", so in a
*small* cell it is weaker evidence: one or two meetings between honest companies usually
go one way too. Some pairs that never met in a small cell are no longer flagged (the
10-tender example above). Pairs with cover bids in a large cell are flagged where graph 1.1
threw them out.

**A fix made with the output in view (no labels involved).** The first implementation of
the cover-bid rule removed cover bids from the loser's bids and multiplied in a separate
cover probability. On the v2 data it flagged **695 pairs (1,372 tenders, 31%)**. The cause
was a logic error, not the data: a single shared tender is always "one-directional", so
every pair that met once was scored as if it had never met. A signal that fires on a
third of all tenders carries no information. It was replaced, before any freeze, by the
single probability above, which tests exactly the rule the team chose. No answer key was
read before or after.

## How blind is this?

- The benchmark answer key was **not read**. No graph result was compared with it.
- The generator's anomaly-planting code was **not read** while writing the rotation
  check. The check follows the definition in the brief and the OECD description of bid
  rotation. However, `docs/benchmark/risk-model-benchmark.md` (public in the repo)
  says that 18 bid-rotation tenders were planted. For that reason the thresholds were
  **not** loosened after seeing 0 flags.
- **Two fixes were made after seeing the output on the app data** (no labels involved):
  1. **Turn-taking** was first "changes ÷ the most changes possible for those win
     counts". A pair with 3 vs 19 wins then scored a perfect 1.0, but one company
     winning 19 times and the other 3 is not taking turns. It is now changes ÷ (wins −
     1), which also needs similar win counts. This removed the only flagged pair.
  2. **Score** was not 0 for pairs that bid against each other, so they topped the
     "nearest misses" list (their 1 − p was high *because* they met). It is now 0 for
     them.

  Both fixes follow from the definition, but they were made with the output in view. Say
  so if asked.
- **The v2 dataset:**
  - It uses a new seed (`HENA_SYNTH_SEED_V2`) and its own answer key
    (`answer_key_v2.json`).
  - That key has been read **once**, by `benchmark/evaluate.py`, for the blind replication
    of the frozen v1 risk model (aggregates per type only; no graph result was compared
    with it). So v2 is no longer a blind test set: **the final risk model v2, including
    any network signals from here, must be evaluated on a fresh v3 test set with a new
    secret seed generated at its freeze.**
  - The rotation thresholds were not changed for v2.
  - The fake-competition planting was added without reading the existing planting
    code. Only the few lines that define how an anomaly is recorded were read (they
    also show the first lines of the rigged-single-bid planting).
  - Exception, by design: the **positions of the fake-competition type can be derived
    from the ownership data** (see [Shared owners](#shared-owners)). The other six types
    stay blind.

## Why these methods

- **A bipartite network** is the natural shape of procurement data: buyers buy, sellers
  sell. Projecting it onto companies only (linking two companies that sell to the same
  buyer) loses who bought what and creates many artificial links.
- **Louvain** is the standard community method:
  - fast (seconds here)
  - needs no target number of groups
  - works with weights
  - widely used in procurement network studies (e.g. Wachs, Fazekas & Kertész 2021,
    *Corruption risk in contracting markets: a network science perspective*)

  With a fixed seed it is repeatable.
- **Top-k share and HHI** are the standard concentration measures. Competition
  authorities use HHI for markets, and the top-supplier share is the plain-language
  version. Both are easy to check by hand.
- **The rotation test** puts the definition in the brief into three checks a reviewer
  can recompute. The hypergeometric probability turns "they never genuinely compete"
  from an anecdote into a number that grows with the evidence. A pair that never met in
  2 tenders is nothing; never competing across 28 is something.

## Limitations (say these before someone else does)

1. **Synthetic data.** The network's shape comes from the generator: buyers get
   "favourite" suppliers, and losing bidders are drawn from the market. Real networks
   will look different.
2. **Ownership is assumed, not calibrated.** The v2 owners are synthetic, built on
   documented assumptions (no real ownership statistics exist for calibration). In v2,
   sister companies compete only in planted tenders, so the shared-owner signal is
   perfect there by construction. Real data would be messier: owners change over time,
   registers are incomplete, and some related companies bid separately for honest
   reasons.
3. **Louvain on a bipartite graph** uses ordinary modularity. A bipartite version
   (Barber 2007) exists but isn't in networkx. Louvain can also give slightly different
   groups for different seeds; we fix the seed and report the modularity. 0.23 means
   the groups are real but loose.
4. **Concentration depends on size.** A buyer with 6 tenders can't have 20 suppliers.
   HHI is shown with the number of tenders, and the table only lists buyers with ≥ 5
   tenders.
5. **The rotation test assumes independence.** In reality, companies don't pick tenders
   at random. They specialise (size, product, region), so two honest companies can
   avoid each other. A flag means "worth a look", not "cartel".
6. **Cover bids in one direction only.** Since graph 1.2, a cover bid (one company always
   losing to the other) counts for rotation. Cover bids in *both* directions (A covers for
   B on B's turns and B for A on A's) look exactly like genuine competition without bid
   prices, so they still count against. Telling them apart needs bid-price analysis (e.g.
   losing bids at a steady margin just above the winner), which isn't covered. Also, an
   honest company that is simply cheaper keeps beating a rival one way: the chance test
   assumes even contests, so it can overrate such pairs.
7. **The subsector is the rule label.** A misclassified tender lands in the wrong market.
8. **Many pairs, many tests.** About 7,300–7,500 candidate pairs are tested, so some will
   look suspicious by chance. The threshold isn't corrected for that, which is one more
   reason to treat flags as leads.
9. **The criterion is broader than "never met"**, so in small cells it is weaker
   evidence (one or two meetings usually go one way by chance). Some never-meeting pairs
   that graph 1.1 flagged are not flagged any more.

## How to change things

- **Settings:** `backend/app/graph/config.py` (`RotationThresholds`, `community_weight`,
  `louvain_resolution`, `top_k`). Any change gives a new graph version automatically.
- **Tests:** `backend/tests/test_graph.py`. It covers:
  - edge weights and the two-block Louvain case
  - the layout
  - concentration by hand
  - the hypergeometric formulas (never meeting, no genuine competition) against brute force
  - every rotation rule, including cover, contested and neutral co-bids
  - storage
  - that the v1 scores stay unchanged
  - the migration
  - all API endpoints, including the login requirement
- **Frontend:** `frontend/src/pages/NetworkPage.tsx`,
  `frontend/src/components/NetworkGraph.tsx`, tests in `frontend/src/App.test.tsx`.

## Five questions a professor will likely ask

**1. "Why a bipartite graph and not a company–company network?"**
Because the data is bipartite: buyers award contracts to suppliers. A company–company
projection links every pair of suppliers of the same hospital. A big hospital with 70
suppliers alone creates 2,415 links, and the graph turns into a hairball dominated by big
buyers. The bipartite graph keeps who bought from whom. We still compute company–company
facts where they mean something: who bid against whom, used by the rotation test.

**2. "What does modularity 0.23 mean? Are your communities real?"**
Modularity compares the share of wins inside groups with what random wiring would give.
0 means no better than random, and values above ~0.3 are usually called clear structure.
0.23 means there are groups of buyers and suppliers that deal with each other more than
chance, but the boundaries are loose: many suppliers also win elsewhere. That's why we
use communities as context (e.g. "is the winner from the buyer's usual circle?") and not
as an accusation.

**3. "How do you know a flagged pair is not just two specialised companies?"**
We don't, and we say so. The test asks one precise question: if these two companies
chose tenders independently, how unlikely is it that they never met? It doesn't model
specialisation, capacity or geography, any of which can make honest companies avoid each
other. That's why a flag is a *tregues rreziku* for a human to check, with the evidence
shown: wins, turn order, bids, the probability.

**4. "You found zero rotation pairs on v1 data. Isn't the method useless?"**
With the first, strict definition, nothing passed all three tests at our threshold, and
we didn't loosen the threshold after the fact. The definition itself was then changed by
a team decision on domain grounds (graph 1.2): judge the pair at the buyer, where a
rotation scheme operates, and treat cover bids as evidence for rotation, as the OECD
describes the pattern. The threshold stayed the same, and the change was frozen before
it was evaluated, on a newly generated dataset. Changing thresholds until the method
finds what we expect would make the benchmark meaningless. The other outputs
(communities, concentration, buyer dependence) are useful signals on their own.

**5. "Why didn't you add these signals to the risk score straight away?"**
Because the v1 score is frozen and has been evaluated once against the answer key. If we
changed it now, its numbers would no longer match the evaluated model. The network
signals go into separate tables. Risk model v2 combines them with the red flags (bid
rotation, shared-owner co-bidding, the buyer's concentration) as a separate model, with
its own freeze and its own blind evaluation on a newly generated dataset (v3) with a new
secret seed, because the earlier answer keys have already been seen. v1 stays in the
code unchanged, so both can be compared on the same fresh data.
