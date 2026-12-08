# Subsector classifier, tender documents, LLM analysis and "Ma shpjego", explained

*For Arbi, who owns the LLM layer and the platform. Plain language first, details after.*

## What it does in one paragraph

Phase 3.3 adds four things around the risk model, **without changing it**:
- a **subsector classifier** that reads a tender's title and guesses its subsector
  (TF-IDF + logistic regression), compared honestly with the keyword rules the risk
  model uses
- short synthetic **tender documents** (criteria and technical specifications in
  Albanian) with known true values
- **document analysis**: the quantity bought (so a **unit price** = winning bid /
  quantity), and requirements that look **tailored to one brand**, read by an LLM
  (Gemini) when a key is set and by rules otherwise
- **"Ma shpjego"**: a plain-Albanian explanation of a tender's risk signals, by the LLM or
  by templates, that never says anything that is not in the data

Like everything in Hëna: *Rezultati tregon sinjale rreziku, jo provë korrupsioni.*

## 1. Subsector classifier

Code: `backend/app/classifier/`, titles in `synthetic/titles.py`.

### The problem: circular titles

The synthetic titles came from 45 templates, written with the same words as the keyword
rules (`reagent`, `stent`, `kirurgj`, …). Any classifier tested on those titles is tested
on phrasings it has seen, and the old "99% subsector accuracy" was circular.

### What we built

1. **More templates** (56 new, 101 in total), many worded without the keyword stems:
   "Shërbim servisi për skanerin CT", "Blerje pelenash për të porsalindurit".
2. **A separate variation step** (`synthetic/titles.py: vary`): synonyms ("Blerje" →
   "Furnizim me"), abbreviations ("lab.", "p/"), word order ("Për laboratorin: blerje
   reagentësh"), lot prefixes, 0–2 typos, missing ë/ç, upper or lower case.
3. **Held-out templates**: about 30% of the templates of every subsector (seeded split,
   public seed) are never used for training. The test is on **phrasings neither method
   was built on**.
4. **A labelled corpus** (`python -m synthetic.titles`, public seed): 40 varied titles per
   template, generic titles ("Blerje materialesh mjekësore") at 8% of medical ones, and a
   "seen" split for contrast. Labels come from the template, never from an answer key.

### The two methods

- **Keyword baseline**: the risk model's own rules (`app/risk/subsector.py`), unchanged,
  title only.
- **Classifier**: TF-IDF on word uni/bigrams and character 2–5-grams of the normalised
  title, then logistic regression. Character n-grams make it robust to typos and
  inflection. C (regularisation) is the only value chosen from data: by cross-validation
  **grouped by template**, on the training templates only.

### Result (held-out templates; full report: [subsector-classifier.md](../benchmark/subsector-classifier.md))

| Test titles | n | Keyword rules | Classifier |
|---|---:|---:|---:|
| Non-generic, held-out templates | 1,160 | **67.0%** | 50.8% |
| … original generator templates | 640 | **87.3%** | 51.6% |
| … new templates | 520 | 41.9% | **49.8%** |
| Generic titles | 91 | 0.0% | 13.2% |
| *Circular test: seen templates, new variations* | 720 | *59.4%* | *99.9%* |

**The keyword rules win** on unseen phrasings: −16.2 percentage points for the
classifier, 95% CI −19.7 to −12.5. What the numbers say:

- **The classifier is robust to surface noise, not to new vocabulary.** On new typos,
  abbreviations and word orders of templates it trained on, it gets 99.9%: the circular
  test would have made it look perfect. On a template with words it never saw ("stentesh
  koronare", "solucionesh infuzive") it has nothing to go on.
- **The rules carry domain knowledge.** Someone typed "stent", "koronar", "infuziv" into
  the keyword list. With 6–11 training templates per subsector, the classifier cannot
  learn that. On the original templates (the rules' home ground) they reach 87%. On the
  new templates they drop to 42%, and there the classifier is slightly better (50%).
- **The rules fail silently to "Tjetër".** On 46% of held-out titles no keyword matched
  and the rules fell back to "Tjetër". Their precision is ~100%, their recall low.

**What the app does with it.** The risk models keep the keyword rules (the frozen v2 and
v3 are not touched). The classifier's label and probability are stored as a second opinion
(`subsector_labels`, `label_source="model"`). On the app's 4,416 v3 tenders it agrees with
the rules on 85%. "Ma shpjego" mentions a disagreement. The honest next step is a
**combination** (rules when a keyword fires, classifier otherwise) or more diverse
training titles. Either has to be tested on templates nobody has seen yet, because these
held-out ones have now been looked at.

## 2. Synthetic tender documents

Code: `synthetic/documents.py`. For 300 supply tenders of the v3 dataset, a short
criteria document: object, reference, fondi limit, the item and its **quantity**,
specifications, delivery terms, qualification criteria.

- The item is one the tender's **title** buys (`TITLE_ITEMS`: "Blerje karburanti" → fuel).
  Service titles (cleaning, security, maintenance) get no document (documents v3.1,
  see below).
- The quantity fits the tender: quantity × a plausible unit price ≈ the fondi limit.
- **Distractor numbers** everywhere: delivery days, warranty months, instalments, pack
  contents ("36 copë në kuti"), turnover in lekë.
- **~25% are tailored** to one fictional brand: named brand/model without "ose
  ekuivalent", "kompatibël vetëm me pajisjen X", exact dimensions without tolerance,
  "distributor i autorizuar i prodhuesit X", "nuk pranohen marka të tjera përveç X", …
- **Hard negatives**: a brand cited "ose ekuivalent", CE/ISO, tolerances ±10%.
- **Two phrasing groups.** `dev` phrasings were written together with the rule-based
  extractor. `held_out` phrasings were written and committed **after the extractor was
  frozen** (git: `74b6833` extractor, then `1ecafbf` held-out phrasings).
- **The truth is kept apart**, like an answer key: `data/benchmark/documents_truth_v3.1.json`,
  never mounted into the backend. Only `benchmark/evaluate_documents.py` reads it. The
  v3 documents use a new secret seed (`HENA_DOCS_SEED`).

## 3. Document analysis: LLM or rules

Code: `backend/app/documents/` (rules, llm, analyze, run), `backend/app/llm/client.py`.

### The provider

Chosen by environment variables, read only by the backend:

| Variable | Meaning |
|---|---|
| `GEMINI_API_KEY` | Gemini key. Set → provider Gemini (default model `gemini-3.1-flash-lite`) |
| `HENA_LLM_PROVIDER` | `gemini` (default), `anthropic`, or `none` to force the fallbacks |
| `HENA_LLM_API_KEY` | key for the chosen provider (overrides `GEMINI_API_KEY`) |
| `HENA_LLM_MODEL` | another model of that provider |

The key is never logged, stored or returned (`/api/llm/status` shows mode, provider and
model only). Only synthetic documents are ever sent to the provider.

### Rules (no key, or a failed call)

`rules.py`:
- **Quantity**: every number written right before a unit word ("1.200 copë", "250
  (flakon)") or next to a unit in a table is a candidate. Words on its line score it:
  "sasi", "gjithsej", "furnizohen" up; "garanci", "afat", "ditë", "muaj", "këste",
  "lekë", "në kuti" down.
- **Tailored**: a sentence is flagged if it names a brand/model/maker and allows no
  equivalent, demands compatibility *only* with one device, demands exact size or weight
  without tolerance, or demands the authorised distributor of one maker. "Ose
  ekuivalent" always clears it.

### LLM

`documents/llm.py` sends the document with fixed instructions and a **JSON schema**
(item, quantity, unit, quantity evidence, tailored requirements with brand and reason).
Then `ground` keeps only what the document supports:
- the quantity only if its evidence is a passage of the document and contains the number
- each requirement only if its text is a passage of the document
- a brand only if it occurs in the document

So the LLM can miss things, but it cannot add a quantity or a requirement that is not
in the text. A refusal, timeout, 429/503 or invalid JSON raises `LLMError`. In `auto`
mode the document then falls back to the rules, and the reason is stored
(`document_analyses.fallback_reason`).

**Unit price** = the tender's winning bid / the extracted quantity (lekë per unit), in
both modes.

### Result on the 300 documents (v3.1)

Frozen first, evaluated once by `benchmark/evaluate_documents.py` (freeze `204b0d7`;
report: [document-extraction-v3.1.md](../benchmark/document-extraction-v3.1.md)). Gemini
(`gemini-3.1-flash-lite`) analysed 298 of 300 documents. The first pass lost 116 calls to
rate limits (429) and timeouts (504). They were repeated twice, one at a time, with the
same model and instructions before the freeze, and the last 2 failures count as wrong.

| | Rules | Gemini |
|---|---:|---:|
| Quantity (and unit, unit price), all 300 | 83.0% | **99.0%** |
| … dev phrasings (137) | 100% | 98.5% |
| … **held-out** phrasings (163) | **68.7%** | 99.4% |
| Tailored: precision | 61.9% | **100%** |
| Tailored: recall | 75.0% | **98.8%** |
| Tailored lines from held-out phrasings found | 9 / 29 | 28 / 29 |
| Named brand right (correct detections) | 98.2% | 100% |

Gemini's two dev misses are the two calls that never got an answer; on the 298 documents
it analysed it got 99.7% of quantities right.

What this says:

- **The rules are perfect only on what they were written for.** 100% on dev phrasings,
  69% of quantities on held-out ones. They miss "Nevoja vjetore: bidon 1200" (unit before
  the number) and fall back to a number in the item name ("5 litra"). They find 9 of 29
  held-out tailored lines ("nuk pranohen marka të tjera përveç X", exact weight, training
  certificate from one maker). They flag "Si shembull, modeli X … pranohen produkte të
  barasvlershme" every time (37 of 37): their "ose ekuivalent" check knows only that
  wording.
- **The rules' recall of 75% is not an improvement.** In the first v3 documents it was
  58.1%. The rules are unchanged and do as before on every phrasing; this sample simply has
  fewer tailored lines in held-out phrasings (29 instead of 49), which the rules mostly
  miss. Read the per-phrasing table in the report, not the headline.
- **Gemini generalises.** It never saw any of our phrasings, so for it dev and held-out
  are the same: 99–100% on quantities, no false positive on 220 untailored documents,
  one miss. The grounding check dropped nothing it needed.
- **Unit price** = winning bid / quantity, so it is right exactly when the quantity is.
- **These documents are clean, short and synthetic.** Real scanned PDFs with dozens of
  lots would be much harder for both modes. The gap between the modes is the finding,
  not the absolute numbers.
- **Availability is the LLM's weak point.** Without retries over a third of the calls
  failed. In "auto" mode a failed call falls back to the rules, so the app's numbers then
  sit between the two columns.

**Why v3.1.** The first v3 documents picked their item at random from the tender's
subsector instead of its title. 244 of 300 didn't match: "Blerje karburanti" got
disinfectant detergent, and security or cleaning *services* got fuel or paper. "Ma shpjego"
then, quite reasonably, called the mismatch suspicious. v3.1 uses the same seed and the
same phrasings, but each document now buys what its title says, and service tenders get
no goods document. The extractors and the prompt didn't change, so the evaluation is still
blind. The first v3 report stays in the repo for reference
([document-extraction-v3.md](../benchmark/document-extraction-v3.md): rules 82.7% on
quantities and 63.5% / 58.1% on tailored requirements, Gemini 99.3% and 100% / 98.9%).
The two runs agree on every conclusion.

## 4. "Ma shpjego"

Code: `backend/app/explain/`. `GET /api/tenders/{id}/explanation`, and on the dashboard a
small card (enter a tender key).

1. **Facts** (`facts.py`): everything the explanation may use, read from the database:
   - tender basics (title, institution, procedure, winner, bid, fondi limit, bidders)
   - the latest risk score and its reasons (labels and evidence such as "6 nga 8 tenderë
     (75%)")
   - the classifier's subsector
   - network signals (rotation, shared owner, buyer HHI)
   - the document analysis (quantity, unit price, tailored requirements)
   - upheld appeals
2. **Template** (`template.py`): fixed Albanian sentences filled with those facts. Always
   available.
3. **LLM** (`llm.py`, only with a key): the model gets the facts and the template text and
   rewrites them for a non-expert, in JSON. `check` **rejects** the answer if it contains
   a number that is not in the facts, or a capitalised name that is not in the facts
   (apart from a short list of ordinary words). Rejected → template, with a reason code
   (`guard_rejected`, `rate_limited`, `no_key`, …; the list is `REASONS` in
   `app/llm/client.py`). The browser only ever gets the code and shows the Albanian text
   for it; the details (status code, the word the guard caught) go to the server log.
4. **The disclaimer is added by the code**, never left to the model.
5. **Cache**: an accepted LLM text is stored with the SHA-256 of its facts
   (`tender_explanations`). When a fact changes (new risk run, new document analysis),
   the old text is not used any more.

## 5. API

| Endpoint | What |
|---|---|
| `GET /api/classifier` | latest held-out evaluation (accuracy, confusion matrices) |
| `POST /api/classifier/predict` `{title}` | classifier + keyword rules for any title |
| `GET /api/llm/status` | mode (`llm`/`rules`), provider, model, reason code; never the key |
| `GET /api/tenders/lookup?key=` | tender by key or reference |
| `GET /api/tenders/{id}/document` | criteria document + every analysis (rules / LLM) |
| `GET /api/documents` | summary of the latest document-analysis run |
| `GET /api/tenders/{id}/explanation[?mode=template]` | "Ma shpjego" |

All need a logged-in user. Phase 4 builds the real tender page on top of these.

## How to run it

```sh
python -m synthetic.titles --out data/synthetic/title_corpus.json
(cd backend && python -m app.classifier.evaluate --corpus ../data/synthetic/title_corpus.json \
    --report ../docs/benchmark/subsector-classifier.md)          # the report (host)
docker compose exec backend python -m app.classifier.run          # label the app's tenders
HENA_DOCS_SEED=<from .env> python -m synthetic.documents           # documents + truth
docker compose exec backend python -m app.documents.run load /data/synthetic/documents_v3.1.json
docker compose exec backend python -m app.documents.run analyze --mode rules \
    --export /data/scores/documents_rules_v3.1.json
docker compose exec backend python -m app.documents.run analyze --mode llm --workers 2 \
    --export /data/scores/documents_llm_v3.1.json
docker compose exec backend python -m app.documents.run retry \
    /data/scores/documents_llm_v3.1.json                          # repeat failed calls
python benchmark/evaluate_documents.py freeze ...                  # then commit the freeze
python benchmark/evaluate_documents.py evaluate ...                # once
```

Tests: `backend/tests/test_classifier.py`, `test_documents.py`, `test_explain.py`;
`synthetic/tests/test_titles.py`, `test_documents.py`;
`benchmark/tests/test_documents_protocol.py`; `frontend/src/components/ExplainCard.test.tsx`.

## Limitations (say these before someone else does)

1. **Everything is synthetic and written by us.** The templates, the variation step, the
   documents, the keyword rules and the rule extractor all come from the same team.
   Held-out templates and phrasings reduce the circularity. They don't remove it: we
   know what kinds of phrasing exist. Real titles and PDFs will be messier (scans, tables,
   several lots per document).
2. **The classifier lost to the rules**, and we report it that way. It needs many more,
   and more varied, real labelled titles than six to eleven templates per subsector.
3. **Generic titles can't be classified** by any method. They cap accuracy at about 93%.
4. **One item per document.** Real criteria documents often have dozens of lots; "unit
   price = winning bid / quantity" then needs the price of each lot.
5. **The unit price is derived, not compared yet.** We store it per tender. Flagging
   prices above the item's median needs many documents of the same item; we have 300
   documents over 28 catalogue items.
6. **The LLM is a black box with a guard, not a guarantee.** Grounding stops invented
   values, but the LLM can still miss a requirement or misread a clever one. Its results
   depend on the model version and the provider's load: the larger Gemini models answered
   503 during development, and a first pass loses about a third of 300 calls to
   429/504 (109 for v3, 116 for v3.1).
7. **The held-out document phrasings have now been seen.** A change to the rules or the
   prompt needs new phrasings (written after the change) and a new secret seed.
8. **The name check in "Ma shpjego" is heuristic.** It catches invented numbers reliably
   and invented proper names mostly. Two gaps: numbers written as words ("dy ditë") are
   not parsed, and an invented *claim* using only words from the facts ("the company is a
   cartel") is not caught by the check, only by the instructions. A live Gemini test on a
   high-risk tender passed the check and stayed with the facts. A human should still read a
   sample before the texts are shown to the public.

## How to change things

- **Classifier settings**: `ClassifierConfig` in `backend/app/classifier/model.py`. Any
  change gives a new version. Evaluate on **new** held-out templates (new holdout seed
  *and* new templates), because the current ones have been looked at.
- **Rules**: `backend/app/documents/rules.py`; LLM instructions and schema:
  `backend/app/documents/llm.py` (`PROMPT_VERSION`). A change needs a new document set
  with a new secret seed and new held-out phrasings, then freeze → evaluate.
- **Another LLM provider**: one class with `complete_json` in `app/llm/client.py`, plus an
  entry in `PROVIDERS` and `DEFAULT_MODELS`.

## Five questions a professor will likely ask

**1. "Your classifier is worse than keyword rules. Why build it?"**
Because we didn't know until we tested it properly. On the old, circular test it would
have scored 99.9%; on held-out templates it scores 50.8% against 67.0% for the rules. That
is a useful result: a bag-of-words model trained on a few templates learns *those
templates*, not the subsector. The rules contain domain vocabulary a person typed in. A
learned model needs many varied real titles. We could get them from real tenders that
carry CPV codes, which give the label for free.

**2. "How do you know the LLM doesn't make things up?"**
We don't trust it; we check it. It must answer in a fixed JSON schema and copy its
evidence from the document. A quantity whose evidence is not in the document is dropped,
and so is a requirement whose text is not in it. For "Ma shpjego", an answer with any
number or proper name that is not in the tender's facts is rejected and the template text
is shown instead. The disclaimer is added by our code. The guard can't make the LLM
*complete*, so we measure recall separately.

**3. "Isn't the document benchmark circular too: you wrote the documents and the extractor?"**
Partly. We separated the two in time: the rule extractor was committed first, and the
held-out phrasings were written after it and never used to tune it (git history shows
the order). The v3 documents use a new secret seed, the truth file lives outside the
backend, and the exports were frozen before the truth was read. The dev/held-out
breakdown in the report shows how much the rules depend on having seen the phrasing. We
still know the *kinds* of tailoring we planted, so the numbers say nothing about
real-world accuracy.

**4. "Why flag 'tailored' requirements at all? Brand names are sometimes legitimate."**
They can be: a hospital may need consumables for a machine it already owns. The EU
procurement directive (2014/24/EU, Art. 42), on which Albania's procurement law is
modelled, allows a named make only when it is justified, and then with "or equivalent".
That's why the output is a *risk indicator* with the exact sentence quoted, not a verdict,
and why "ose ekuivalent" clears a brand reference. An analyst reads the flagged sentence
and decides.

**5. "What happens without an API key, or when the provider is down?"**
Everything still works. The rules extract quantities and tailored requirements, and the
templates write "Ma shpjego" from the same facts. Every LLM failure (no key, 429, 503,
timeout, refusal, invalid JSON) is caught, the rule or template result is used, and the
reason is stored and shown. The report gives both modes on the same 300 documents, so
the trade-off is visible.
