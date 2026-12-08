# Analyst feedback (human in the loop), explained

*For Avni, who owns the risk model and its validation. Plain language first, details after.*

## What it does in one paragraph

Analysts and admins can now say what they think of a tender after reading its page:
- **E konfirmuar si e dyshimtë**: it does look suspicious
- **Alarm i rremë**: the model flagged something that is fine
- **E paqartë**: can't tell

They can add a short note (at most 280 characters). Hëna stores who said it and when, and
which score the model showed at that moment. A new page, **Vlerësimet**, adds up the
labels:
- how the labels compare with the model's ranking
- how much analysts agree with each other (Cohen's kappa)
- a list called **Shqyrto më pas** that suggests which tenders to review next

**The labels change nothing in the model.** The frozen scores (v3, the app's model, and
v2 next to it) stay exactly as they are. The labels are collected for a future model and can be exported as a CSV.

## Why labels matter

The risk model has a basic problem, written in its own explainer: there are **no labelled
cases**. Nobody has told us which real tenders were corrupt. That's why:
- the models' weights (v2 and v3) are *reasoned, not learned*
- every test so far (four blind benchmarks) uses anomalies we planted ourselves in
  synthetic data

Analysts' labels are the first step out of that:

1. **A check against human judgement, not against our own generator.** "Of the 50
   highest-ranked tenders, analysts confirmed 8" is a different kind of evidence from
   "the model finds the anomalies we planted".
2. **Training data for a later model.** With enough labels, the weights could be learned
   instead of reasoned, or a model could be trained to predict *"an analyst would confirm
   this"*.
3. **Finding the model's blind spots.** A false alarm with a note ("the deadline was a
   public holiday") points at an indicator that fires for a harmless reason.

## How to use it

| Where | Who | What |
|---|---|---|
| Tender page, section *Vlerësimi i analistit* (link "Vlerësojeni ↓" under the verdict) | analysts, admins | Pick one of the three labels, add an optional note, save. Change or withdraw your own label at any time. See the other analysts' labels and notes. After saving, a link goes to the next tender to review |
| `/vleresimet` (menu item *Vlerësimet*) | analysts, admins | Counts, *Shqyrto më pas*, the comparison with the model, agreement between analysts, who labelled how much, CSV export |
| anywhere | viewers | Nothing: no section, no menu item. The API answers 403 to every label request |

## How it works, step by step

Code:
- backend: `backend/app/feedback/` (`stats.py` holds the pure maths, `service.py` the
  database queries) and `backend/app/routers/feedback.py`
- frontend: `frontend/src/components/LabelPanel.tsx`, `frontend/src/pages/FeedbackPage.tsx`,
  `frontend/src/lib/feedback.ts`

1. **Storage.** Table `tender_labels` (migration `0009`), one row per analyst and tender
   (a unique constraint):
   - the label and the note (a database check keeps the note at 280 characters or less)
   - `model_version` and `score_at_label`: what the model showed when the analyst decided
   - `created_at` (first label) and `updated_at` (last change)
2. **Saving.** `POST /api/tenders/{id}/labels` creates or replaces *your own* label.
   - There is no way to change someone else's.
   - `DELETE` withdraws your own.
   - A note of only spaces is stored as no note; 281 characters is refused (422).
3. **Who may see what.** Every feedback endpoint requires the analyst or admin role. The
   tender page data (`GET /api/tenders/{id}`) did not change: it never contains labels or
   notes, so a viewer has no way to receive one.
4. **Per tender, one verdict.** When several analysts labelled a tender, the comparison
   with the model uses the strict majority. A tie counts as *e paqartë*: the analysts didn't
   settle it.
5. **Comparison with the model** (`GET /api/feedback/summary`):
   - per risk level (i lartë / i mesëm / i ulët): how many tenders were labelled, and how
     many were confirmed, false alarms or unclear
   - per *top k* (the first 50 and 200 rows of the Tenderët list, same order): the same counts
   - **"Konfirmuar"**: confirmed ÷ (confirmed + false alarm), so unclear tenders don't count
     either way
   - **AUC on the labelled tenders**: how often a confirmed tender has a higher score than a
     false alarm (0.5 = coin flip, 1 = always)
6. **Agreement** (same endpoint). For every pair of analysts, on the tenders both of them
   labelled:
   - **observed agreement**: how often they gave the same label
   - **Cohen's kappa** (next section)

   With exactly two analysts the headline number is their kappa. With more, it is the mean
   over all pairs (**Light's kappa**). A pair with fewer than 10 shared tenders is marked
   "pak tenderë, ende e pasigurt".
7. **Shqyrto më pas** (`GET /api/feedback/next`), see [Active learning](#active-learning-in-simple-words).
8. **CSV export** (`GET /api/feedback/export.csv`). One row per label:
   - tender key and title
   - label, note, user
   - model version and score at labelling time
   - today's score and level
   - both timestamps

   It starts with the same data notice as the tender CSV, plus the line that labels don't
   change the model. Cells starting with `=`, `+`, `-` or `@` get a `'` in front, so a
   spreadsheet doesn't run a note as a formula.

### Cohen's kappa, with numbers

Two analysts label the same 10 tenders. They agree on 8, so the **observed agreement** is
0.8. But some agreement happens by luck. Say each of them calls half of the tenders
"confirmed":
- the chance that they both say "confirmed" is 0.5 × 0.5 = 0.25
- the chance that they both say "false alarm" is also 0.25
- so **chance agreement** = 0.5

Kappa measures how far beyond chance they got:

> κ = (observed − chance) / (1 − chance) = (0.8 − 0.5) / (1 − 0.5) = **0.6**

So 1 is perfect agreement, 0 is what chance alone would give, and below 0 is worse than
chance. The page reads values with the usual Landis and Koch scale:

| κ | reading |
|---|---|
| ≤ 0.20 | i dobët |
| 0.21–0.40 | i pakët |
| 0.41–0.60 | mesatar |
| 0.61–0.80 | i mirë |
| > 0.80 | pothuajse i plotë |

That exact example is a unit test, and every kappa and AUC is also checked against
scikit-learn on random data.

Kappa is undefined when both analysts used one and the same label for everything (then
chance explains all of the agreement). The page then says *e papërcaktuar* instead of
dividing by zero.

## Active learning in simple words

Labelling takes time, so the question is **which tenders to label first**. Picking at
random wastes effort:
- most tenders are clearly unremarkable
- the very top ones are clearly flagged

The useful labels are where the model is *on the fence*.

In Hëna the decision that matters is "i lartë or not", at score 90. A tender at 89.9 and
one at 90.1 are on different sides of that line, but the model has almost no reason to
separate them. A human label there teaches a future model the most. This is called
**uncertainty sampling** (more exactly *margin sampling*: closeness to the decision line).

The sentence on the page: *"Tenderët afër pragut të rrezikut të lartë (90) janë ata ku
modeli është më pak i sigurt, prandaj një vlerësim njerëzor aty i mëson më shumë një
modeli të ardhshëm."*

The list:
- sorts tenders by **distance to 90**, closest first (ties by tender key)
- leaves out tenders **you** already labelled
- leaves out tenders that **already have two labels** (they already give agreement data)

A tender that one *other* analyst labelled stays in your list on purpose. Your label gives
it a second opinion, which is what kappa needs. Scores in the list have one decimal, so
89.9 doesn't read as "90".

## Labels never change the frozen model

- Nothing in `app/feedback/` writes to `risk_scores`, `red_flags` or any graph table.
  `app/risk/`, `app/graph/`, `benchmark/` and `data/` were not changed.
- A test (`test_labels_never_change_the_frozen_scores`) labels, relabels, withdraws and
  reads the summary. Afterwards every row of `risk_scores` must be identical.
- No answer key is read. The comparison is with the analysts' labels only, never with the
  planted anomalies.

Why not let the labels nudge the scores right away? See question 2 below.

## Tests

- `backend/tests/test_feedback.py` (16 tests). It uses 20 hand-made tenders with
  hand-set scores, so every expected number can be worked out on paper:
  - consensus
  - kappa: by hand, against scikit-learn, edge cases
  - AUC against scikit-learn
  - login and roles: viewers get 403 everywhere and never see a note
  - who and when are stored, with the score the analyst saw
  - you can change only your own label
  - the note limit
  - the scores stay unchanged
  - the summary numbers, including top-k
  - the order and exclusions of the review list
  - the CSV, including formula safety
- `frontend/src/pages/FeedbackPage.test.tsx` (5 tests):
  - a viewer sees no panel, loads no label and has no menu item
  - an analyst labels with a note (counter, 280 limit) and gets the next-tender link
  - the page is closed to viewers
  - the page shows the queue with its one-sentence reason, the comparison and kappa
  - with no labels yet, one calm empty state and a link to the first tender

## Limitations (say these before someone else does)

1. **The data is synthetic.** Analysts judge fictional tenders. Their labels are human
   judgement about *what the page shows*, not facts about real procurement. On this data,
   "confirmed" means "an analyst finds it suspicious", not "it was corrupt".
2. **Anchoring.** Analysts see the score and the reasons before they decide, so the labels
   lean towards the model. A blind mode (hide the score until after labelling) would
   measure agreement more fairly.
3. **The labelled tenders are not a random sample.** Most come from *Shqyrto më pas*, so
   they sit near the threshold, and analysts also open the top of the list. The
   "confirmed" percentages and the AUC describe *the labelled tenders*, not the model's
   precision. The page says so. An honest precision estimate needs a random sample on top.
4. **Small numbers.** With a few dozen labels, kappa and AUC move a lot with each new
   label. Pairs under 10 shared tenders are marked.
5. **"E paqartë" means two things:** "I can't tell" from one analyst, and "the analysts
   disagreed" for a tied tender.
6. **Only the latest label is kept.** Changing your label overwrites it (`updated_at`
   moves, `created_at` stays). There is no history of earlier opinions.
7. **Reloading the synthetic data deletes the labels.** A new dataset means new tenders,
   so the old labels have nothing to point at. Export the CSV first.
8. **Notes are free text.** The box says "pa emra personash", but nothing enforces it.
   They are short, hidden from viewers, and included in the CSV, so treat the export as
   internal.
9. **Margin to the threshold is not a calibrated uncertainty.** The score is a percentile,
   not a probability (question 5).

## How to change things

- **Note length:** `NOTE_MAX` in `backend/app/models.py`. The database check needs a new
  migration if it changes; the frontend reads `note_max` from the API.
- **Which "top k":** `TOP_K` in `backend/app/feedback/service.py`.
- **When a tender leaves the review list:** `ENOUGH_LABELS` (2) in the same file.
- **The threshold:** `HIGH` in `backend/app/explore/levels.py` (shared with the levels).
- **Kappa's "few" mark:** `MIN_SHARED` in `backend/app/feedback/stats.py`.
- **Using the labels for a model:** export the CSV.
  - Keep confirmed as positive and false alarm as negative, and drop unclear.
  - Train only on labels from before a cut-off date, and test on a **random** sample
    labelled after it.
  - Freeze before evaluating, as with every model in Hëna.

## Five questions a professor will likely ask

**1. "If the labels never change the model, what are they for?"**
They are the ground truth we never had. Today the models are checked only against anomalies
we planted ourselves. Labels are an independent, human signal. They let us (a) see where
analysts and the model disagree, and (b) later train or tune a model on real judgements.
Keeping them separate from the scores means every score in the app still comes from one
frozen, versioned model that can be reproduced and benchmarked.

**2. "Why not update the model automatically when analysts give feedback?"**
For four reasons:
- **Too few labels:** a few dozen labels would make the weights jump.
- **Biased sample:** the labels come from active learning (question 3), so a model
  trained on them alone learns the region near the threshold.
- **Benchmark leaks:** the benchmark's rule is "freeze first, then evaluate". A model that
  changes under the analysts' hands can't be frozen.
- **Self-confirmation:** analysts see the score (anchoring), so feeding their labels
  straight back would partly teach the model its own opinion.

So we collect, export, and retrain deliberately: new version, frozen, evaluated on held-out
labels.

**3. "Your active-learning sample is biased. Can you still say anything about precision?"**
Not from these labels alone, and the page says so. Uncertainty sampling picks the tenders
that are most useful to *learn* from, not a representative sample to *measure* on. For an
unbiased estimate you label a random sample (or a stratified one, re-weighted by how
likely each tender was to be picked). The natural next step is to mix 10–20 % random
tenders into *Shqyrto më pas* and report precision only on those.

**4. "Why Cohen's kappa and not just the percentage of agreement?"**
Because agreement by luck can be high. If both analysts call 90 % of tenders "confirmed",
they agree 82 % of the time by chance alone (0.9 × 0.9 + 0.1 × 0.1). Kappa subtracts that.
Cohen's kappa is defined for two raters. With more we report the mean over all pairs
(Light's kappa). Alternatives:
- **Fleiss' kappa** assumes the raters of each item are random people from a pool.
- **Krippendorff's alpha** also handles missing labels.

We chose pairwise Cohen because each number is easy to explain and to check against
scikit-learn.

**5. "The score is a percentile. Why is 'close to 90' where the model is least certain?"**
Fair point: the score isn't a probability, so "certainty" here means **margin**, the
distance to the line where the app's decision (i lartë or not) flips. A tender at 89.9 and
one at 90.1 get different labels in the app for almost no reason, so a human label there
resolves the most doubt about that decision. Other options:
- calibrate the score to a probability, once enough random labels exist
- **query by committee**: label where v2 and v3 disagree most

## The pages and the data, at a glance

```
tender page ──(analyst / admin)──► POST /api/tenders/{id}/labels ──► tender_labels
                                                                         │
Vlerësimet ◄── /api/feedback/summary, /next, /export.csv ◄── reads ──────┤
                                                                         │
risk_scores (frozen v3) ── read only ────────────────────────────────────┘
```
