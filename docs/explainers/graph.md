# The company graph, explained

*For Fabian, who owns the graph analysis. Plain language first, details after.*

## What it does in one paragraph

The graph looks at **who wins from whom**. It draws every institution and every company
that won a tender as a dot. A line joins an institution and a company when that company
won at least one of its tenders. From this picture it computes three things:

- **groups** (communities) of buyers and suppliers that mostly deal with each other
- **concentration**: how much of each institution's money goes to its top suppliers
- **possible bid rotation**: pairs of companies that take turns winning at the same
  buyer but never bid against each other

The results are stored as **network signals** per tender, company and institution, in
their own tables. They **do not change the v1 risk score**; they are inputs for risk
model v2. Like everything in Hëna, a signal is a *tregues rreziku*, not proof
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
   Companies that never won (62 of 365) have no line, so they are not drawn, but their
   bids still count for the rotation check.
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
5. **Bid rotation** (`rotation.py`). The check runs per **cell** = one buyer × one
   subsector. Take every pair of companies A, B that each won **≥ 2** tenders in the
   cell. The pair is flagged when all three tests pass:

   | Test | Question | Default |
   |---|---|---|
   | Never against each other | In how many tenders of this subsector (any buyer) did *both* A and B bid? | must be 0 |
   | Taking turns | List the cell's tenders won by A or B by date (A B A B …). What share of steps changes the winner? | ≥ 50% |
   | Not chance | If A and B picked their tenders in the cell at random, how likely is it that they'd never meet? | ≤ 0.25 |

   The "not chance" number (`p_no_meeting`) works like dealing cards. The cell has n
   tenders. A bid on a of them, B on b. The chance that two random hands of a and b
   cards from a deck of n share no card is C(n−a, b) / C(n, b). Example: 10 tenders, A
   bid on 6, B on 4. Two random hands would avoid each other only 0.5% of the time, so
   "they never met" is suspicious. In a cell of 200 tenders with 2 bids each, never
   meeting is normal (98%).

   `score` = (1 − p_no_meeting) × turn-taking, from 0 to 1, used to rank pairs. It is 0
   if they *did* bid against each other. Every candidate pair is stored, flagged or not,
   so near misses can be inspected.
6. **Signals and storage** (`signals.py`, `run.py: store`). Five tables, all replaced on
   each run (see [data-model.md](../data-model.md#network-signals-phase-3-migration-0004)):
   - **per tender:** winner's and buyer's community; winner's share of the buyer's
     spending; buyer's top-3 share and HHI; rotation flag, score, partner, evidence
   - **per company:** community, number of buyers, wins, bids, value won, largest share
     held at one buyer, how many different companies it ever bid against, rotation
     pairs
   - **per institution:** concentration (above), community, rotation pairs
   - **rotation pairs** and **run** summary (`network_runs`)

   Each row carries the graph version, e.g. `graph-1.0-ecaa717a83`, a hash of the
   settings in `config.py`.
7. **Layout for the page** (`network.py: layout`). Each community gets a disc sized by its
   number of members. The discs are placed on a spiral, largest in the middle, without
   overlapping. Inside each disc a spring layout (linked dots pull together, all dots
   push apart) arranges the members. Positions are stored, so the page doesn't recompute
   them.

### API and page

All endpoints need a login. They read the latest run.

| Endpoint | Returns |
|---|---|
| `GET /api/network/summary` | version, summary numbers, settings, `owner_data` |
| `GET /api/network/graph` | nodes (with community and position), edges (wins, value), communities |
| `GET /api/network/companies/{id}` | company signals, top buyers, rotation pairs, owner note |
| `GET /api/network/institutions/{id}` | concentration, top suppliers, flagged rotation pairs |
| `GET /api/network/rotation?flagged_only=true` | rotation pairs: flagged first, then nearest misses |
| `GET /api/network/concentration` | most concentrated institutions (≥ 5 tenders), by HHI |
| `GET /api/network/tenders/{id}` | the network signals of one tender |

The page **Rrjeti** (`/rrjeti`) draws the network with each community in its own colour.
- Clicking a group chip zooms to that cluster and fades the rest.
- Clicking a dot (or finding it with the search box) highlights its lines and opens its
  details on the right.
- Under the graph are the rotation table (with *why not* for near misses) and the
  concentration table.

## Shared owners: not available

The schema has a place for shared owners (`company_owner_links`, a keyed hash, shown only
as *"pronar i përbashkët"*). **The synthetic data has no owner information: the table is
empty** (`owner_links = 0` in every run). So the graph has **no shared-owner links**, and
none were invented. The API returns `owner_data.available = false` with a note, and the
page shows *"Pa të dhëna për pronarët"*. With real ownership data, owner links would be
the strongest network signal. Two "competitors" with the same owner is a classic red flag.

## What it found on the app's synthetic data

Run `graph-1.0-ecaa717a83`, 4,413 tenders:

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
  model v2 is frozen, and not by looking at benchmark results.

**The v1 risk scores were not changed.** A SHA-256 of all `risk_scores` and `red_flags`
rows was identical before and after the graph run (4,413 scores, 30,891 flags), and a test
checks the same on every CI run.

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
- Risk model v2 must be evaluated on a **newly generated dataset with a new secret
  seed**, as the benchmark report already requires.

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
  can recompute. The hypergeometric probability turns "they never met" from an anecdote
  into a number that grows with the evidence. A pair that never met in 2 tenders is
  nothing; never meeting in 20 is something.

## Limitations (say these before someone else does)

1. **Synthetic data.** The network's shape comes from the generator: buyers get
   "favourite" suppliers, and losing bidders are drawn from the market. Real networks
   will look different.
2. **No ownership data.** The strongest network signal (shared owners) isn't possible
   here.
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
6. **Rotation only in its strict form.** Cartels often submit cover bids (they *do* bid
   against each other, but to lose on purpose). That needs bid-price analysis, e.g. cover
   bids just above the winner, and isn't covered here.
7. **The subsector is the rule label.** A misclassified tender lands in the wrong market.
8. **Many pairs, many tests.** 7,473 candidate pairs are tested, so some will look
   suspicious by chance. The threshold isn't corrected for that, which is one more
   reason to treat flags as leads.

## How to change things

- **Settings:** `backend/app/graph/config.py` (`RotationThresholds`, `community_weight`,
  `louvain_resolution`, `top_k`). Any change gives a new graph version automatically.
- **Tests:** `backend/tests/test_graph.py`. It covers:
  - edge weights and the two-block Louvain case
  - the layout
  - concentration by hand
  - the hypergeometric formula against brute force
  - every rotation rule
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

**4. "You found zero rotation pairs. Isn't the method useless?"**
On this data, with the strict definition, nothing passes all three tests at our
threshold, and we didn't loosen it after the fact. The sensitivity table shows where it
would start finding pairs: if "never against each other" only counts at the same buyer,
27 pairs pass. Choosing between the two readings is a design decision, and we will make
it before v2 and evaluate on fresh data. Changing thresholds until the method finds what
we expect would make the benchmark meaningless. The other outputs (communities,
concentration, buyer dependence) are useful signals on their own.

**5. "Why didn't you add these signals to the risk score straight away?"**
Because the v1 score is frozen and has been evaluated once against the answer key. If we
changed it now, its numbers would no longer match the evaluated model. The network
signals go into separate tables. Risk model v2 will combine them with the red flags (for
example: rotation flag, the winner's share of the buyer, the buyer's HHI). v2 will then
get its own freeze and its own blind evaluation on a newly generated dataset with a new
secret seed, because the current answer key has already been seen.
