# Contributing to Hëna

## Roles

| Member | GitHub | Owns |
|---|---|---|
| Fabian Haxhiaj | @FabianHaxhiaj22 | `pipeline/` crawling + cleaning, cloud/deployment, graph analysis. Repo owner. |
| Avni Zeneli | @Duke-sketch | Risk model: red flags, Isolation Forest, scoring, SHAP, validation page. |
| Arbi Varvarica | @A4bi | LLM layer (quantity extraction, explanations), backend API and frontend. |

Everyone reviews everyone; the owner of an area has the final say on its PRs.

## Before your first commit

Do the **Privacy setup** in the [README](README.md#1-privacy-setup-required-for-every-teammate-once-per-clone):
noreply git email, GitHub email-privacy settings, and `git config core.hooksPath .githooks`.
Never bypass the hooks with `--no-verify`.

## Branch workflow

`main` is always deployable. Nobody pushes directly to `main` after the initial skeleton.

1. Update and branch from `main`:
   ```sh
   git switch main && git pull
   git switch -c <name>/<short-topic>      # e.g. avni/red-flags, arbi/llm-quantities
   ```
2. Commit in small steps with clear messages (see below). The hook adds the
   `Co-authored-by` trailers for the rest of the team automatically.
3. Push and open a pull request:
   ```sh
   git push -u origin HEAD
   gh pr create --fill --base main
   ```
4. CI must be green (privacy scan, backend, frontend, pipeline, compose smoke test).
5. At least one teammate reviews. Merge with **"Squash and merge"** or **"Create a merge
   commit"**; delete the branch afterwards.

## Commit messages

```
<area>: <what changed, imperative>          e.g.  pipeline: cache raw tender JSON responses

Why the change is needed, anything a reviewer should know.
```

Areas: `pipeline`, `backend`, `frontend`, `model`, `llm`, `docs`, `ci`, `repo`.

## Rules that are never negotiable

* **Privacy:** no personal emails, phones or addresses anywhere (code, commits, docs, seed
  data, logs). Never store or show names of individual people from the data; only
  companies and institutions. Ownership overlap is shown only as "pronar i përbashkët".
* **Provenance:** every stored value is `real`, `derived` (with evidence) or `simulated`.
  Simulated values exist only in Sandbox mode, next to anonymized names.
* **Language:** say "tregues rreziku", never "korrupsion". Keep the disclaimer:
  "Rezultati tregon sinjale rreziku, jo provë korrupsioni."
* **Secrets:** only in `.env`. Generated passwords are shown once and never logged.
* **Scraping:** respect robots.txt, at most 1 request/second, generic User-Agent.

## Notes for Windows

Run frontend tests from a path with an upper-case drive letter (`C:\...`). With a
lower-case `c:\` working directory (VS Code sometimes does this), Node loads two copies
of vitest and the jest-dom matchers disappear (`Invalid Chai property`).
