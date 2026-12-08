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
with this same code ([risk-model explainer](risk-model.md#risk-model-v2)). Risk model v3
uses a redesigned rotation test, **graph 1.3**: a small group taking turns at one buyer
([below](#rotation-in-graph-13-turn-taking-of-a-small-group)). With v3 as the app's
model, the network page shows graph 1.3's groups, read back from v3's stored flags; graph
1.2's pairs are shown only when the app runs on v2
([risk-model explainer](risk-model.md#v3-in-the-app)). Like everything in Hëna, a signal is a *tregues rreziku*, not proof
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
| `GET /api/network/rotation?flagged_only=true` | graph 1.2's rotation pairs (v2): flagged first, then nearest misses |
| `GET /api/network/rotation-groups` | graph 1.3's turn-taking groups (v3, the app's model), from v3's stored flags |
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

## Rotation in graph 1.3: turn-taking of a small group

Code: `backend/app/graph/turns.py`, settings `TurnTakingThresholds` in
`backend/app/graph/config.py`, tests `backend/tests/test_graph_turns.py`. Used by
[risk model v3](risk-model.md#risk-model-v3). Graph 1.2 stays exactly as it was: risk model
v2 keeps using it (`python -m app.graph.run`, table `network_rotation_pairs`), the network
page shows its pairs when the app runs on v2, and `GRAPH_CODE_VERSION` is still `graph-1.2`, so v2's version does not change.
Graph 1.3 has its own version string (`ROTATION_CODE_VERSION = "graph-1.3"`), which goes
into v3's model version.

### Why a new test

In the one blind evaluation of v2, graph 1.2's rotation flag fired on **11% of all
tenders and on none of the 16 planted rotation tenders**. Two causes can be seen in the
definition itself, without looking at any answer key:

1. **"Alternation ≥ 50%" is what chance gives.** Two companies with equal win counts in
   random order change winner about half the time. The threshold separated nothing.
2. **Two-way cover bids counted as genuine competition.** In a rotation scheme, B covers on
   A's turns and A covers on B's turns, so each "beats" the other. Graph 1.2 called that
   *contested* and threw the pair out. Its own limitations section already said so
   (limitation 6 below).

### How real rotation schemes work (the design is built on this)

The OECD *Guidelines for Fighting Bid Rigging in Public Procurement* (2009) and the
detection checklists that competition authorities publish describe bid rotation like this:
- **A small group of regular suppliers** (typically 2–5 firms) shares out the contracts of
  **one buyer** in one market.
- **The designated winner changes from tender to tender**, so that every member gets its
  turn and the shares stay roughly even. That is the point of rotating: nobody wins all,
  and no single supplier looks dominant.
- **The others submit cover bids** that are meant to lose, so the tender looks competitive.
  Cover bidders turn up on the group's tenders. Each member covers for the others, so the
  covers go both ways.
- While the scheme runs, **the group holds most of that market**. Outsiders rarely win
  where the group bids, otherwise the scheme fails.

Honest competition can look similar in parts: a few regular suppliers, frequent meetings,
wins spread between them. What it does not produce is a winner order that changes *more
regularly than chance*, combined with members showing up *specifically on each other's*
tenders.

### The test

Per cell (one buyer × one subsector), tenders in date order. Candidate groups: 2 or 3
companies, each with **at least 3 wins** in the cell.

| Step | Question | Measure |
|---|---|---|
| Turns | In what order did the group win? A date on which two members won (e.g. lots) is not a turn. | sequence, `changes` |
| Turn-taking beyond chance | If the same wins came in random order, how likely are at least this many winner changes? | `p_turns`, exact count of orders |
| Stable small group | From the first to the last turn, of the cell's tenders on which a member bid, what share did the group win? | `group_share` ≥ 0.5 |
| Cover bids (supporting) | On how many turns did another member bid and lose, compared with how often each member bids on tenders that outsiders won? | `p_cover` |
| Combined | Turns and covers together (Fisher's method); covers may only lower the probability, and trying two readings costs a factor 2 | `p_group` |
| Many groups | Multiply by the number of groups tested in the cell (Bonferroni) | `p_adjusted` ≤ 0.01 |

A group is **flagged** when it is *tested* (every member ≥ 3 turns, `group_share` ≥ 0.5),
`p_turns` ≤ 0.10 and `p_adjusted` ≤ 0.01. **Strength** is 0.5 at the threshold and 1 when
`p_adjusted` is 100 times smaller: min(1, 0.5 + 0.25 × log10(0.01 / p_adjusted)). The flag
covers the group's wins from its first to its last turn.

**Examples** (all in the tests):
- A, B, C take turns A B C A B C … four times, the other two cover-bid every time, and
  outsiders win ten other tenders without the group bidding: `p_turns` = 0.032,
  `p_cover` < 10⁻⁹, flagged at full strength. Graph 1.2 rejects the same pairs as
  "contested".
- A B A B A B with nothing else: one random order in ten does that. **Not flagged.**
- A B × 6 (twelve turns), no cover bids, no outsiders: `p_turns` = 2/924 = 0.002, flagged
  with strength 0.67. Turn-taking alone is enough when it is long.
- The same group in blocks (A A A A B B B B C C C C) with cover bids everywhere:
  `p_cover` is tiny, but the order is not turn-taking (`p_turns` = 1). **Not flagged**:
  covers only support.

### Why each value (domain reasons, set before any v3 or v4 result)

- **3 wins each.** With 2 turns each, even a perfect A B A B is what a random order gives
  one time in three. Turn-taking cannot be told from chance below 3.
- **Groups of 2 or 3.** Documented rotation cartels are small. Every extra member size
  multiplies the number of candidate groups, and so the correction, faster than it adds
  cases.
- **`group_share` ≥ 0.5, counted where a member bid.** A scheme holds most of the market it
  shares out. Only tenders on which a member bid count, because a subsector is not always
  one market: "Tjetër" mixes fuel, cleaning, food and repairs, and tenders for things the
  group never offers say nothing about it.
- **`p_turns` ≤ 0.10.** The order itself must lean towards rotation. Cover bids without
  turn-taking describe a different pattern (one dominant firm with companions), which the
  repeat-winner and shared-owner indicators cover.
- **Cover bids judged against outsider tenders** with the rule of succession,
  (bids + 1) / (tenders + 2). Honest regular bidders bid on many tenders, so meeting each
  other is expected. Cover bidders turn up on the group's own tenders. With fewer than 5
  outsider tenders there is nothing to compare with, and cover bids are not used (the
  project's usual minimum of 5 tenders, as for repeat winners and trends).
- **Bonferroni over the groups tested, α = 0.01 per cell.** Thousands of groups are
  examined, so chance patterns are certain somewhere. A rotation flag names companies, so a
  false alarm is costly. Only groups that pass the two structural gates count as tested.
  Neither gate depends on which member won which turn, and that order is exactly what the
  turn-order test shuffles, so leaving the other groups out of the count is valid
  ("independent filtering", Bourgon, Gentleman & Huber, *PNAS* 2010).
- **Strength 0.5 to 1.** A flag at the threshold is real but borderline evidence. 100
  times stronger than needed is as strong as this test gets.

### What changed during development (with the output in view, no labels)

On a development dataset generated with a **public** seed (`hena-v3-dev-public-seed`; its
answer key was never opened), the first implementation flagged **0 groups**. Only 8 of
27,814 candidate groups passed the structural gates. Two parts of the definition were
wrong for the data's structure, not for its labels:
1. `group_share` was measured against *all* of the buyer's tenders in the cell. In the
   catch-all "Tjetër" cells no single product group can hold half. It is now measured on
   the tenders where a member bid (reason above).
2. The Bonferroni factor counted every candidate group, up to 11,480 in one cell, including
   groups that could never pass. It now counts the groups that pass the order-independent
   gates (independent filtering, above).

After these two changes, 2,315 groups are tested on the development data and **none is
flagged** (graph 1.2 flags 6% of the same tenders). No threshold was changed after that.
The design was frozen before the v4 test set existed.

### On the v4 test set (blind)

Graph 1.3 was frozen with risk model v3 before the v4 test set existed. In the one blind
evaluation ([report](../benchmark/risk-model-v3-evaluation-v4.md)):
- It fired on **6 of 4,417 tenders (0.1%), and all 6 are planted rotation tenders**: 6 of
  the 26 planted (23%), no false flag.
- Graph 1.2 (in v2), on the same data, fired on 103 tenders (2.3%) and caught none.
- 20 of the 26 planted rotation tenders are still missed. The test is strict by design and
  was not loosened.

Before the freeze, on the v3 test set (the app's data), graph 1.3 fires on 11 tenders,
against 479 for graph 1.2. That count was seen and nothing was changed because of it.

### Graph 1.3 limitations

1. **Specialised suppliers can alternate honestly.** If a buyer orders product X from A in
   spring and product Y from B in autumn, A B A B is a purchasing calendar, not a cartel.
   Cover bids help (specialists don't bid on each other's products), but they only support.
2. **Block rotation is missed.** A cartel that gives each member a whole year (A A A B B B)
   does not alternate tender by tender, and this test looks for that.
3. **Small schemes stay invisible.** A rotation of 3 + 3 tenders is a 1-in-10 pattern, and
   no honest statistic can call it strong. The test is built to stay quiet there.
4. **Bonferroni is conservative** for overlapping groups (a trio and its pairs are not
   independent tests), so the test misses some real patterns in large cells, by design.
5. **No bid prices.** Cover bids are usually priced to lose (well above the winner), and
   the winning bid stays close to the estimate. Bids have prices in the data, but this
   test does not use them yet. That is the natural next step.
6. **The p-values assume an exchangeable order of wins.** Seasonal purchasing or contract
   periods break that assumption. They mostly produce *fewer* changes than chance, which
   makes the test conservative rather than wrong.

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

- **Graph 1.3 and the v4 test set:**
  - The generator's anomaly-planting code was **not read** while designing graph 1.3. The
    design follows the OECD description of bid rotation (above). Its weaknesses were
    known only from the public per-type results (0 of 16 found, 11% fired).
  - It was checked on a development dataset with a **public** seed (key never opened). Two
    definition errors were fixed with that output in view, as described above.
  - The v4 seed (`HENA_SYNTH_SEED_V4`) was created only after risk model v3, including
    graph 1.3, was frozen. The v4 key has been read once, by `benchmark/evaluate.py`.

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
- **Graph 1.3 (rotation for risk model v3):** `TurnTakingThresholds` in the same file and
  `backend/app/graph/turns.py`; it has its own version, `ROTATION_CODE_VERSION`. Don't bump
  `GRAPH_CODE_VERSION` for a 1.3 change: risk model v2's version depends on it. Tests:
  `backend/tests/test_graph_turns.py` (exact turn probabilities against brute force and an
  independent formula, cover bids, Fisher's method, every rule on small hand-made buyers,
  and that graph 1.2 rejects two-way cover bids that 1.3 accepts).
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
