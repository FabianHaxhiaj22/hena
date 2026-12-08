# The platform (Phase 4a), explained

*For Arbi, who owns the platform. Plain language first, details after.*

## What it does in one paragraph

Phase 4a turns the analysis of Phase 3 into pages an analyst can work with:
- a **tender search** with filters, sorted by risk, with a CSV export
- a **tender page** that shows why a tender scored high
- a **company profile**
- an **institutions leaderboard** and a page per institution
- links between all of them and the network page

It **computes nothing new**. Every number on these pages was already stored by the frozen
risk model (v3, the app's model; v2 before it), the company graph, the classifier and the document analysis. The platform
reads those tables and puts them side by side. Like everything in Hëna: *Rezultati tregon
sinjale rreziku, jo provë korrupsioni.*

## The pages

| Page | Address | What it shows |
|---|---|---|
| Paneli | `/` | Phase status, risk levels, tenders per year, how often each indicator fires, subsectors, the riskiest tenders and institutions, "Ma shpjego" by key |
| Tenderët | `/tenderet` | Search with filters, sorted by the v3 score (switch to v2), 25 per page, CSV export |
| Tenderi | `/tenderet/:id` | Level and score, SHAP reasons, the 11 indicators with evidence, "Ma shpjego", network signals, document analysis (Gemini and rules), subsector (rules and classifier), bids, appeals |
| Kompania | `/kompanite/:id` | Wins, win rate, value, buyers, wins per year, sister companies, rotation pairs, risk of its won tenders |
| Institucionet | `/institucionet` | Leaderboard: average risk, share of high-risk tenders, single-bid share, HHI, top supplier's share, a sparkline of average risk per year, the filter *Me rritje të dukshme* ([trends](#institution-trends-si-ka-ndryshuar)) |
| Institucioni | `/institucionet/:id` | Rank, risk overview, tenders per year, *Si ka ndryshuar* (four yearly charts with unusual years marked), top suppliers, rotation pairs, KPP appeals |
| Rrjeti | `/rrjeti?nyje=c:12` | The existing network page. The selected node is now in the URL, and the side panel links to the profile pages |
| Vlerësimet | `/vleresimet` | Analysts and admins only: labels on tenders, how they compare with the model, Cohen's kappa, *Shqyrto më pas* (Phase 4c, [feedback.md](feedback.md)) |
| Metodologjia | `/metodologjia` | Synthetic data, risk model v3 (worked example, families and weights, limitations), levels, v1/v2/v3 on the v4 test, graph, LLM and its fallback, sources |

**Everything links together.** A tender links to its institution, winner, bidders,
rotation partner and sister companies, and to both nodes on the network page. A company
or institution links to its tenders in the search (pre-filtered), to its partners and to
the network page. Every indicator in a risk overview links to the search filtered by that
indicator.

## How it works, step by step

Code: `backend/app/explore/` (levels, evidence, search) and
`backend/app/routers/explore.py`. Frontend: `frontend/src/pages/` (TendersPage,
TenderDetailPage, CompanyPage, InstitutionsPage), `components/` (TenderTable, RiskLevel,
charts, Profile, ExplainPanel), `lib/platform.ts`.

1. **Which model.** The platform shows the app's model (`levels.py: risk_version`): the
   latest `risk-3.*` version in `risk_scores` when there is one (today
   `risk-3.0-a86e9cab8d`), otherwise the latest `risk-2.*`. A later `--model v1` run adds
   v1 rows but doesn't change what the pages show.
2. **Levels.** The score is a percentile (v3: half the rank among all tenders, half within
   the subsector; v2: within the subsector), so the levels are bands of that ranking
   (`levels.py`):

   | Level | Score | Share of the ranking (v3: the whole list; v2: the subsector) |
   |---|---|---|
   | i lartë | ≥ 90 | top 10%, the operating point of every benchmark report |
   | i mesëm | 70–89.9 | the next 20% |
   | i ulët | < 70 | the rest |

   They are a display choice. They change no score and were chosen without looking at
   any answer key. The tender page shows the level first, with the number smaller.
3. **Search** (`search.py`). One query joins the tender, institution, winner and the
   score of the model in use (v3 unless the switch says v2), then adds each filter:
   - **Date range**: on `announced_on`.
   - **Subsector**: the rules' subsector, the one the score is ranked in.
   - **Risk level**: one or more bands.
   - **Institution / winner**: by id.
   - **Value range**: on the winning bid, else the fondi limit.
   - **Free text**: on title, key or reference.
   - **Indicators**: a tender stays only if **every** selected indicator fired in that model's run
     (AND, one `IN (…)` subquery per indicator). "Fired" means `red_flags.triggered`: strength above 0 for the graded ones.
   - **Sort**: by score (default, highest first), date or value; the tender key breaks ties.
   - **Model** (`model=v3|v2`, default: the app's model, v3 when stored): which stored
     risk model's score, levels and indicators the list and its CSV export use. The page
     shows it as a switch, *v3 (modeli i aplikacionit)* / *v2 (modeli i mëparshëm)*, keeps
     `?model=v2` in the URL and does not count it as a filter. Every other page reads v3
     ([risk-model explainer](risk-model.md#v3-in-the-app)).
4. **Filters live in the URL.** The page's URL parameters are the API's own
   (`/tenderet?flag=bid_rotation&level=larte` calls
   `/api/tenders?flag=bid_rotation&level=larte&page=1&page_size=25`). A search can be
   bookmarked or sent as a link, and back/forward work. Unknown codes are rejected (422).
5. **CSV export** (`/api/tenders/export.csv`). The same filters and order, all rows (cap
   20,000), with:
   - a UTF-8 BOM, so Excel shows ë and ç
   - five `#` notice lines first: synthetic data, the calibration source (Veljanov &
     Fazekas 2026, Mendeley, CC BY-NC-SA 4.0), KPP via the Open Contracting registry
     (CC BY 4.0), that the file is shared under CC BY-NC-SA 4.0, and the disclaimer
   - the model version
   - text cells starting with `= + - @` get a leading `'`, so a spreadsheet never runs
     them as formulas
6. **Indicator evidence** (`evidence.py`). For each of the eleven indicators the tender
   page shows whether it fired, its strength, its weight and one sentence of evidence
   built from the stored `observed_value`, `threshold` and `evidence`. For example:
   - "Fituesi ka fituar 6 nga 8 tenderë (75%)…"
   - "Fituesi dhe X fitojnë me radhë… p = 0,143"
   - "Ofertuan bashkë kompani me pronar të përbashkët: A dhe B"

   Company ids become names. Owner codes are never in the evidence and never shown. Weights
   are shown only when the stored version is the one in the code.
7. **"Ma shpjego"** on the tender page calls the existing 3.3 endpoint, **only when the
   user clicks**. With a key it is a Gemini call, cached per set of facts. In the browser
   check, Gemini's answer for SIN-T-004342 was rejected by the grounding check: it used
   "Spitalin", a capitalised word that isn't in the facts. The page showed the template and the reason, as designed.
8. **Aggregates.** The company, institution and dashboard pages use two shared queries:
   - **Risk overview**: level counts, mean score, how often each indicator fired.
   - **By year**: tenders, value, mean score, single-bid share, high-risk count.

   The leaderboard adds the graph's HHI and top-supplier share. Institutions are ranked
   only among those with at least 10 tenders, the concentration indicator's own minimum.
9. **Charts** are small hand-written components (`components/charts.tsx`), no chart
   library:
   - one series each, in the app's colour tokens
   - a hover tooltip and a "Shiko si tabelë" table under every column chart
   - level colours always come with the level's name
   - years without tenders appear as zero columns, so the axis never jumps

## Read-only by design

The platform never writes. A test (`test_the_platform_only_reads`) calls every new
endpoint and checks that `risk_scores`, `red_flags`, `network_tender_signals` and
`subsector_labels` have the same row counts afterwards. The risk model (`app/risk/`) and
the graph code (`app/graph/`) are imported only for labels and weights, never changed.
`app/routers/network.py` is reused for the counterpart, sister-company and rotation
queries.

Since Phase 4c there is one exception: analysts' labels on tenders, written to their own
table `tender_labels` and never to the model's tables ([feedback.md](feedback.md)).

## Tests

- `backend/tests/test_platform.py` (19 tests). Runs the real graph and the frozen v2 on a
  small synthetic dataset (public test seed), adds a v3 run where a test needs it, and
  checks:
  - login is required everywhere
  - the level bands
  - sorting and pages
  - the AND indicator filter, against the database
  - every other filter, and that unknown codes are rejected
  - CSV notice, rows and formula escaping
  - the tender page (11 indicators, evidence exactly where an indicator fired, weights)
  - the classifier's second opinion and the shared-owner names (and no owner codes)
  - company totals against the search
  - the leaderboard order and the institution page
  - the dashboard sums
  - the bid ratio is sent unrounded
  - v2 still shown after a v1 run
  - v3 becomes the app's model once stored, the search can switch back to v2, and v3's
    rotation evidence describes the whole group
  - read-only
- `frontend/src/lib/platform.test.ts`: URL ↔ API parameters, export link, active-filter
  count, axis ticks, filled years.
- `frontend/src/pages/TendersPage.test.tsx`: URL filters reach the API, the rows link to
  tender/institution pages, the export link carries the filters, ticking an indicator
  writes it into the URL and resets the page; the risk level component.

Browser check: every page was opened logged in with the test account in Edge (Playwright),
screenshotted, with no console error, page error or failed request, and no horizontal
scroll at phone width (390 px).

## The tender dossier (PDF)

**What it is.** The button *Shkarko dosjen (PDF)* in the tender page's header downloads
`hena-dosja-SIN-T-….pdf`: the tender's whole risk story on A4 paper, for someone who
wants to file it, print it or send it on. The server makes it
(`GET /api/tenders/{id}/dossier.pdf`), in the same editorial style as the app: ink on
paper, the app's fonts, red only for risk.

**What it contains, in this order:**

| | Section | What it shows |
|---|---|---|
| | Cover | Hëna logo, title and code, a one-sentence summary, the date generated, the model versions (risk, graph, document analysis), a table of contents with page numbers |
| 1 | Verdikti | The level in words with the three-step meter, the score smaller, and one plain sentence of what it means |
| 2 | Pse? | The stored reasons (indicators and SHAP features) as bars: red for indicators, grey for the anomaly model |
| 3 | Provat | Each fired indicator with its evidence sentence, group, strength and weight; the quiet ones in one line |
| 4 | Sinjalet e rrjetit | Rotation, shared owners, the buyer's concentration, and a small diagram of the buyer and the tender's companies |
| 5 | Dokumenti | Tailored requirements quoted, then quantity, unit price and requirements side by side: LLM and rules |
| 6 | Ma shpjego | The explanation (see below) and which kind it is |
| 7 | Faktet | Buyer, winner, values, dates, procedure, status, subsector, the bids, KPP appeals |
| 8 | Metodologjia | One short paragraph each on the data, the score and levels, reasons, the graph, the document analysis, "Ma shpjego", and the versions |

Every page has the page number (*Faqja 2 nga 6*) and the footer *Të dhëna sintetike ·
Rezultati tregon sinjale rreziku, jo provë korrupsioni.*

### How it works

Code: `backend/app/dossier/` (`content.py`, `pdf.py`, `fonts/`), the endpoint in
`backend/app/routers/tenders.py`, the button in `frontend/src/components/DossierButton.tsx`.

1. **Same data as the page.** `content.build` calls the tender page's own function
   (`tender_detail`), then reads the document analyses and "Ma shpjego". It computes
   nothing new, so the PDF and the page can't disagree.
2. **Layout.** ReportLab (pure Python, no browser or system libraries). The cover and the
   body pages are two page templates. The table of contents needs the page numbers, so the
   document is built twice (`multiBuild`). The canvas keeps every page until the end and
   then writes *Faqja X nga Y* and the footer on each.
3. **Fonts.** The app's two fonts, Schibsted Grotesk and Source Serif 4 (both SIL Open
   Font License, licence files next to them). They were cut from the variable fonts into
   fixed weights and trimmed to the Latin ranges (Albanian, quotes, dashes, ≤ ≥). Each PDF
   embeds only the letters it uses. Without embedding, a PDF viewer would substitute its
   own font, and ë or ç could come out wrong. ReportLab quietly falls back to Helvetica
   (not embedded) for table cells, so every table style sets the font explicitly. A test
   fails if any font in the file is not embedded.
4. **The diagram.** The buyer on the left, the companies on the right. A grey line is a
   bid and the thick ink line the winning bid. Red marks risk only: a solid bracket for
   possible rotation, a dashed one for a shared owner. A rotation partner that didn't bid
   on this tender gets a dashed box. Past 14 companies, the rest become "+ N".
5. **"Ma shpjego" never calls the LLM here.** The dossier uses the LLM text cached for
   the tender's current facts (written when someone clicked *Ma shpjego*). Before printing,
   it runs the grounding check again. If there is no such text, or the check fails, it
   prints the template. A note under the text says which one it is. The disclaimer is
   added by the code.
6. **Who can download it.** Every logged-in role (admin, analyst, viewer), through the
   same `get_active_user` check as every other page: 401 without a session, 403 until the
   first password is changed. The response is `no-store`, so no browser or proxy keeps a
   copy.
7. **What it never contains.** Analyst labels and notes are internal. `content.TABLES`
   lists every table the dossier may read: the tender, its bids and appeals, the model
   outputs, the documents and the cached explanations. `users`, `audit_events` and
   `tender_labels` aren't on it.

A dossier takes about 0.1–0.3 s to make and is 65–70 KB.

### Tests

`backend/tests/test_dossier.py` (14 tests; real graph and frozen v2 on a small synthetic
dataset; the document generator's answer key is never bound):

- login needed (401), 403 before the first password change; admin, analyst and viewer can
  download; `application/pdf`, attachment, `no-store`
- the eight sections are in order, and the cover's table of contents lists them
- on **every** page: the footer and *Faqja i nga n*
- verdict, reasons and evidence equal the tender page's API; the fired indicators equal the
  stored `red_flags`
- facts, network, document (rules and LLM) and the no-document text
- the diagram: rows capped, rotation and shared-owner marks, every label inside the margin
- every font embedded, every character the dossier prints exists in the fonts, ë ç Ë Ç
  extracted back from the PDF
- "Ma shpjego": the template without a cache, the cached LLM text when grounded, the
  template again when the cached text names someone invented; the LLM is never called
- every SQL statement while building three dossiers is recorded: only tables in
  `content.TABLES`, never `users`, `audit_events` or `tender_labels`, no writes
- with analyst labels present (PR #12), a stored note never reaches the PDF (skipped until
  then; checked on a test merge)
- 20+ different tenders lay out without errors

`frontend/src/pages/TenderDetailPage.test.tsx`: the link points at the endpoint, downloads,
and isn't fetched in advance.

### Limitations of the dossier

- **A snapshot.** The PDF shows the database at the time it was made. The cover's date and
  model versions say which run it comes from. A newer run makes a different dossier.
- **The LLM text is only as fresh as its cache.** If nobody opened *Ma shpjego* since the
  facts last changed, the dossier prints the template.
- **Not a tagged PDF (PDF/UA).** Screen readers get the text in reading order, but not its
  headings and tables as structure.
- **No download limit, like the CSV export.** Fine for synthetic data. Real data would need
  a role check or a watermark with the user's name.

### Two questions a professor will likely ask

**1. "Why make the PDF on the server instead of letting the browser print the page?"**
Printing depends on the browser: its page breaks, margins, header lines and fonts. We need
a page number and the same footer on every page, and ë and ç printed correctly
everywhere, so we control those. The server embeds the fonts, numbers the pages and writes
the footer on each one. It does it the same way every time, and a test can open the file
and check it. The data comes from the same function as the page, and the download goes
through the same login check as the API.

**2. "How do you know the dossier doesn't leak internal notes or print something the
LLM made up?"** Two guards, both tested. For internal data, the dossier may read only the
tables on an explicit list. A test records every SQL statement while dossiers are built
and fails on any other table, so analyst labels, users and the audit log can't slip in
unnoticed. A second test stores a label with a note and checks it never reaches the PDF.
For the LLM, the dossier never asks it anything. It only reuses text that already passed
the grounding check, checks it again, and otherwise prints the fixed template. The "risk
signal, not proof" sentence is printed by the code on every page.

## Institution trends (Si ka ndryshuar)

**What it is.** Each institution's page has a section *Si ka ndryshuar* ("how it has
changed") with four yearly charts:
- number of tenders
- single-bid share
- average risk score
- top supplier's share

A year is marked (red column, ▲) when a metric is clearly above the institution's **own**
usual level. The page says this in one plain sentence. The exact rule is in a tooltip on
the words *i pazakontë*. On the *Institucionet* leaderboard, each institution has a small
line of its average risk per year. The filter *Me rritje të dukshme* keeps the
institutions with a marked year in the last three years of the data.

### The rule

Code: `backend/app/explore/trends.py` (`mark`). For each institution, year and metric:

1. **The year needs at least 5 tenders.** Smaller years are drawn grey, not hidden, with
   "Pak tenderë: nuk krahasohet" in the tooltip and the table view. They are never
   marked, and they are left out of every baseline.
2. **The baseline is the institution's earlier years**, only those with at least 5
   tenders. There must be at least 3 of them, or the year isn't judged.
3. **Marked when the value is above `mean + max(2 × sd, floor)`**, using the sample
   standard deviation of the baseline. The floor is +5 tenders, +10 points of risk, or
   +10 percentage points for the two shares. Without it, a flat history (sd ≈ 0) would
   mark a change of one tender.

Why only earlier years: a year's mark never depends on what came after it. A new year of
data adds new marks but never changes an old one. Why the institution's own history:
hospitals differ a lot in size and in what they buy. A regional hospital with 25%
single-bid tenders every year is not news; one that goes from 10% to 60% is.

**The metrics.** Tenders are counted by `announced_on`. The single-bid share and the
average score are the same numbers as the profile's "tenders per year" (a test checks
this). The top supplier's share is the company graph's own definition (share of the value
won, by winning bid; by count if no values), applied to one year. The biggest supplier
can be a different company each year. A test checks that all years pooled give exactly
the graph's stored `top1_share`.

**Read-only.** Everything is computed on request from the tenders, the stored scores of
the app's model (v3) and the winning bids: two grouped queries for all institutions, then the rule in Python.
Nothing is stored. `app/risk/`, `app/graph/`, `benchmark/` and the data are untouched.
No answer key is read.

### On the dev data

108 institutions over 2013–2025. Of 844 institution-years, 620 have fewer than 5 tenders,
so most years of small institutions are grey. 536 metric-years could be judged; 40 were
marked (7.5%) at 14 institutions. 8 institutions have a marked year in 2023–2025, so the
filter keeps 8 of the 66 on the default leaderboard (≥ 10 tenders).

### Tests

- `backend/tests/test_trends.py` (15 tests):
  - the rule on hand-made series: a clear jump is marked; the floor stops a flat history
    from marking a small change; exactly at the threshold is not marked; it needs 3
    earlier years; small years are never marked and never in a baseline; later years
    don't change an earlier mark; each metric has its own floor
  - the top supplier's tie-breaking, and the recent window
  - on a generated dataset (public seed) plus one hand-made institution with a known
    jump: the yearly numbers equal an independent count from the database and the
    profile's "by year"; all years pooled give the graph's stored top supplier share;
    the leaderboard's line equals the institution page; the filter keeps exactly the
    institutions with a recent mark and combines with the minimum tenders; login
    required; nothing written
- `frontend/src/lib/trends.test.ts`: the sentence, the tooltip built from the backend's
  constants, formats, the sparkline's breaks at small years, its fixed 0–100 scale and its
  words for screen readers.
- `frontend/src/pages/InstitutionsPage.test.tsx`: the four charts, a small year greyed
  and not marked even with a higher value, only the metric that jumped is marked, the
  tooltip, the table view's usual level and threshold, the sparkline and the "▲ 2025: …"
  note, and the filter in the URL (`?rritje=1` → `jump=true`).

Browser check: the leaderboard (with and without the filter) and two institution pages,
light and dark, at 1400 px and 390 px, with the test account. No console errors, failed
requests or horizontal scroll.

### Limitations of the trends

- **Some marks are chance.** With normal year-to-year noise, a value lands above
  `mean + 2 sd` of 3 earlier years about 1 time in 9, and of 10 earlier years about 1 in
  20. With four metrics and up to 13 years, an institution will sometimes be marked for
  nothing. The floor lowers this; it doesn't remove it. A mark is a reason to look.
- **Small years are noisy even at 5 tenders.** With 5 tenders, a share moves in steps of
  20 points, and the top supplier holds at least 20% by construction. That's why there's
  a floor and a minimum, but a 5-tender year is still a thin basis.
- **Only rises are marked.** A sudden drop in tenders or competition isn't flagged.
- **The average score mixes subsectors**, like the leaderboard (limitation 2 below). A
  year that buys a different mix of things can move it.
- **Early years have no baseline.** The first three years with enough tenders can't be
  judged, so an institution that was unusual from the start looks "usual".

### Two questions a professor will likely ask

**1. "Why compare an institution with its own past, and why 2 standard deviations?"**
Institutions aren't alike. A big regional hospital and a small health centre have
different sizes, suppliers and markets, so one national threshold would always mark the
same institutions. The question here is "did this buyer change?", so the baseline is its
own earlier years. Mean + 2 sd is the usual control-chart rule of thumb: for normal noise
about 2–3% of years would cross it if the mean and sd were known. Ours are estimated from
few years, so the real rate is higher (about 1 in 9 with 3 earlier years), and we say so.
The minimum of 5 tenders and the floor exist because a standard deviation from three tiny
years means little. The numbers are display choices, not tuned on any answer key, and
they live in one file.

**2. "Isn't marking a jump with many metrics and years just multiple testing?"**
Yes, and we don't hide it. Four metrics over up to 13 years is dozens of checks per
institution, so some marks are chance. On the dev data 7.5% of checks were marked, within the
range chance alone could give with short baselines. So a mark is shown as "arsye për të
parë më nga afër, jo provë", like every risk signal in Hëna, and it never changes a score.
What makes it useful is what comes next: the analyst opens that year's tenders and reads
the evidence. Correcting for multiple tests (e.g. Bonferroni) would mark almost nothing
with 3–10 points per series. A model of all institutions together (a hierarchical model)
would be the next step with real data.

## Layout and widths

The editorial style from Phase 4b keeps its tokens in `frontend/src/index.css`. Widths are
part of them, so every page follows one rule: **data may use a wide screen, reading text
may not.**

| Token | Value | Used for |
|---|---|---|
| `container-page` | 1480 px; 1840 px from 1792 px wide (`3xl`); 2320 px from 2400 px (`4xl`) | The page frame |
| `max-w-measure` | 68ch (about 65–75 characters a line) | Every paragraph, page intro, section standfirst and evidence sentence |
| `max-w-story` | 104rem | The tender page, a story read top to bottom: it stays centred instead of stretching |
| `3xl`, `4xl` | 112rem, 150rem | Breakpoints for wide desktop screens (the 1920 px and 2560 px class) |

What grows on a wide screen: the tender search table (wider title and buyer columns, a
wider filter column), the leaderboards and profile tables, the chart grids and card rows on
Kreu and Metodologjia, and the network graph (taller) with its details panel (24rem → 28rem
→ 32rem). Below 1792 px nothing changed. Checked at 390, 1440, 1920 and 2560 px.

**No section leaves half the row empty.** The reading width keeps paragraphs comfortable,
but on its own it put text on the left of a full-width section and left the right half bare.
So a section whose content is narrower than the row does one of three things:
- **pairs** the text with something on the right: a table, a list or a note;
- **spreads** short items across the row;
- or **centres** the block (empty states, the 404 page).

The paragraphs keep `max-w-measure`; only the layout around them changed.

| Page | Section | Now |
|---|---|---|
| Metodologjia | *Detajet teknike* | From 1280 px the explanation is on the left and the table or list on the right: the weights table, the three network indicators, the three parts of document reading. The text column is 38rem up to 1535 px and the measure (68ch) above it. From 1792 px the points on the right sit as three columns, so no line runs past the measure. The four limits of v3 are a grid of their own (two columns, four from 2400 px). Stacked below 1280 px (`More` with `aside` or `wide`, `Points`) |
| Metodologjia | *Burimet dhe licenca* | Three cards side by side: the calibration data (Mendeley), the KPP appeals (Open Contracting) and Hëna's own data and CSV exports, each with its title, licence and link |
| Metodologjia | *Tre nivele* | The scale uses the whole row; each level's label sits under its band |
| Eksploro modelin | Results | The summary and the rank chart stick below the *Eksplorim, nuk ruhet* bar. The bar's height is measured (`useSize`), so the panel never slides under it when the bar wraps. The chart is drawn at the panel's width (one SVG unit per pixel), so it fills the panel without getting taller. Stacked on phones as before |
| Institucioni | *Si ka ndryshuar* | The rule on the left, the verdict and the legend on the right, in the charts' two columns |
| Institucioni, Kompania | Top suppliers / *Ku fiton* | The ranked list has the whole row in two columns (1–5, then 6–10; `BarList columns`); the two short sections share the row under it |
| Vlerësimet | *Analistët dhe modeli* | The headline sentence beside the three figures; *Pajtimi* and *Kush ka vlerësuar* side by side (main story and sidebar) |
| Llogaria ime | | The password form beside the account's details (name, user, role, created) |
| Rreth nesh | *Teknologjitë* | The stack spread across the row, each with what it does in Hëna |

Also fixed: an opened *Shiko si tabelë* table widened its column and caused a horizontal
scroll on phones (Kreu, Kompania, Institucioni). The table's box now has `contain:
inline-size`, so it scrolls inside its box instead.

Checked at 390, 1280, 1440, 1920 and 2560 px, light and dark, with every `<details>`
open: no horizontal scroll, no console errors. Already balanced, unchanged: Kreu, Tenderët,
the tender page, Institucionet, Rrjeti, the login page, 404, and the admin users page (a form
beside a table).

**The top menu stays on one line from 1024 px up** (`frontend/src/layout/AppShell.tsx`,
`frontend/src/lib/nav.ts`). Below 1024 px the phone menu opens from the ☰ button, as before.
- **1024–1535 px:** Metodologjia and Rreth nesh sit under **Më shumë** (a small disclosure
  menu; Escape or a click outside closes it, and it is underlined when one of its pages is
  open). "Eksploro modelin" shows as **Eksploro**; the link keeps its full name for screen
  readers and in its tooltip.
- **1024–1279 px:** the links are 15 px with tighter spacing, and the help and theme buttons
  show only their icons (as before).
- **From 1536 px (`2xl`):** every page stands in the bar with its full label.

Checked at 1024, 1280, 1366, 1440 and 1920 px: the links end at least 100 px before the
buttons on the right.

## Quiet text and motion

**Less text.** A page title is followed by at most one short line, and sections say only
what is not already visible. Context that is worth knowing but is not a warning is a
quiet one-line `Note`, with details in a small "i" (`InfoTip`) on hover, focus or tap.
Info banners (`Alert tone="info"`) are small and muted; warnings and errors keep their
weight. Vlerësimet with no labels yet shows "Ende pa vlerësime" and a button to the
first tender to review, not a row of zeros.

**Motion** helps the eye follow what changed. It never decides what is shown. The rules:

- Every animation runs for 150–500 ms with an ease-out curve. Nothing bounces or spins.
- Text is never held back. The only hidden content is a section below the fold, and it
  rises in as it is scrolled to.
- Everything is off with the system setting *reduce motion*, and when printing.

| Where | What moves | How |
|---|---|---|
| Every page | Fades in with a slight rise | `.page-enter` (AppShell) |
| Sections below the fold | Rise in on scroll; chart marks inside wait for it | `useScrollReveal`, `.rv-wait` |
| Top-5 tenders on Kreu | Cards fade up one after another, 60 ms apart | `data-stagger` |
| Figures | Count up from zero (from the old value when a filter changes) | `CountUp`, `StatTile` |
| Bars and columns | Grow from their baseline | `data-reveal="x"` / `"y"` |
| "Pse?" on the tender page | Reason bars fill one after another | `data-reveal="x"` + `.seq` |
| Sparklines | The line draws left to right, then its dots appear | `data-reveal="line"` / `"dot"` |
| Verdict | The level squares fill one by one | `LevelMeter animate` |
| Hover | Cards lift, table rows highlight, links underline with a short slide | `.lift`, `tbody tr`, `.link-slide` |
| Tender list | When the order changes, rows slide to their place and new rows fade in; the old list dims while the new one loads | `useFlip`, `.row-in`, `.busy-fade` |
| Loading | Grey skeleton blocks with a soft shimmer, not a spinner | `PageLoader`, `SkeletonLines` |
| Logo | The moon grows from a thin crescent to its phase, on the first load only | `Logo` (SVG `animate`) |
| Rreth nesh | The hero's moon changes phase very slowly (crescent to half and back, 24 s); the five figures count up; sections and cards rise in on scroll; team cards lift on hover | `Moon` in `AboutPage.tsx`, `CountUp`, `data-stagger`, `.lift` |
| Network graph | Nodes settle in from nearer the centre, then the links fade in; hovering a node fades the rest | `.net-settle`, `.net-node` |

Two loops are allowed because they only signal waiting: the skeleton shimmer (1.6 s) and
the three breathing squares in a busy button (0.9 s). The third is the moon on Rreth nesh:
24 s a cycle, slow enough to read as stillness, and absent with reduce motion.

**Rreth nesh** (`frontend/src/pages/AboutPage.tsx`) is the most visual page: a hero with the
moon and one sentence, "Hëna në shifra", a six-step pipeline linking to Metodologjia, the
journey from the idea (October 2026) to v3 (dates from the pull requests' merges),
three principles, the team with what each member owns, the stack and the short notes on
Universiteti Polis and on building with AI tools. Its figures are never typed in by hand
where the app knows them: tenders analysed, risk indicators and the years the data covers
(first to last year with tenders, 13 for 2013–2025) come from `/api/stats/dashboard` and
`/api/risk/meta`. The models (3) and blind test sets (4) come from the repository
(`REPO_FACTS`, with their sources in a comment) and change only with a new model or test.
A count of reviewed pull requests used to stand there. It went stale with every merge, and
it can't be computed at build time either: pull requests are merged by fast-forward, so git
keeps no merge commit or PR number to count, and the frontend container has no `.git`.

The classes are in the "Motion" block of `index.css`, and the hooks are in
`frontend/src/lib/motion.ts`.

## Limitations (say these before someone else does)

1. **Levels are relative.** Because the score is a percentile, about 10% of the tenders
   are "i lartë" by construction (v3: of the whole list; v2: of every subsector), even in
   a clean dataset. The level means
   "riskier than its peers". It doesn't mean "risky" in absolute terms.
2. **The average score of an institution or company is a rough summary.** It mixes
   subsectors (each ranked separately), and with few tenders it is unstable. That's why the
   leaderboard defaults to institutions with ≥ 10 tenders and shows the count next to it.
3. **"Rotation" has a known weakness.** v3's test (graph 1.3) is strict: in the blind
   evaluation it flagged 6 tenders, all planted rotations, but missed 20 of 26. v2's test
   found none. The pages show the evidence the model has and don't claim more.
4. **The classifier is shown, not used.** When it disagrees with the rules, the page says
   so and says the rules were more accurate on unseen templates (67% vs 51%).
5. **Document analysis exists for 300 of 4,416 tenders.** The other tender pages say so.
6. **No per-page permissions.** Every logged-in user (admin, analyst,
   viewer) can see every page and export the CSV. With synthetic data that's fine. With
   real data an export limit or role check would be needed.
7. **Visual design** came in 4b (editorial style, cards instead of tables on phones,
   the tender page as a story, the walkthrough). The pages and the API described here
   did not change; only how they look.

## How to change things

- **Level bands**: `HIGH` and `MEDIUM` in `backend/app/explore/levels.py`. The
  Metodologjia page and the dashboard text describe them; update those too.
- **A new filter**: add it to `TenderFilters` and `base_query` (`search.py`), to
  `filters_dep` (`routers/explore.py`), and to `SINGLE_KEYS`/`MULTI_KEYS` in
  `frontend/src/lib/platform.ts`. The URL and the export follow automatically.
- **Evidence wording**: `describe` in `backend/app/explore/evidence.py`.
- **CSV notice**: `CSV_NOTICE` in `routers/explore.py`.

## Five questions a professor will likely ask

**1. "Why show a level and not just the score?"**
Because a bare 0–100 number invites false precision: 87 vs 91 is not a meaningful
difference, and people read "91" as "91% likely corrupt". The score is a rank within the
subsector, so we show the band first ("i lartë": top 10% of its peers) and the number
small. The bands follow the top-10% point that every benchmark report uses, and the
Metodologjia page says they are relative by construction.

**2. "Can a user trust the filter 'show tenders where these flags fired'?"**
Yes. It reads the same `red_flags` rows the score was built from (same model version),
and a tender passes only if *all* selected indicators fired. The backend test compares
the API's answer with a direct database query for the same flags. The tender page then
shows the evidence for each indicator, so the user can check why it fired.

**3. "Doesn't the CSV export let people spread fake data as if it were real?"**
Every file starts with notice lines saying the data is synthetic, naming the calibration
source and its licence (CC BY-NC-SA 4.0, which the derived data keeps), and repeating that
the results are risk signals and not proof of corruption. The tenders and companies have
obviously synthetic keys (SIN-T-…, NIPT SIN…). Cells are escaped so a spreadsheet can't
run them as formulas.

**4. "How do you know the platform doesn't change the model's results?"**
It only reads. The frozen models (v1, v2, v3) and the graph code are untouched (the diff touches neither
`app/risk/` nor `app/graph/`), and a test calls every new endpoint and checks the model
tables are unchanged. The version shown on every page is the stored one, and a later v1
run doesn't replace it.

**5. "What does the LLM add on the tender page, and what if it says something wrong?"**
Two things. First, Gemini's document extraction (quantity, unit price, tailored
requirements), shown next to the rule-based result so the two can be compared. Every
value quotes the sentence it came from. Second, "Ma shpjego", a plain-language summary
written only from the tender's stored facts. The code rejects an answer with any number
or name that isn't in the facts and shows the template instead, with the reason. We saw
this happen during the browser check. The disclaimer is added by our code, not by the
model.
