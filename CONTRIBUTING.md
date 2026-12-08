# Contributing to Hëna

## Roles

| Member | GitHub | Owns |
|---|---|---|
| Fabian Haxhiaj | @FabianHaxhiaj22 | `pipeline/` and calibration, the company graph, monitoring, institution trends. Repo owner. |
| Avni Zeneli | @Duke-sketch | Risk models v1–v3 (red flags, Isolation Forest, SHAP, scoring), the blind benchmarks, analyst feedback, what-if exploration. |
| Arbi Varvarica | @A4bi | LLM layer (document analysis, "Ma shpjego"), backend API and frontend, the PDF dossier. |

Everyone reviews everyone; the owner of an area has the final say on its PRs.

## Before your first commit

Do the **Privacy setup** in [docs/development.md](docs/development.md#privacy-setup-once-per-clone):
noreply git email, GitHub email-privacy settings, and `git config core.hooksPath .githooks`.
Never bypass the hooks with `--no-verify`.

## Authorship: who did the work is the author

Most work happens on Fabian's computer, but every commit must be **authored by the team
member who actually did that work**, so all three of us show up as GitHub contributors.
The committer stays the person whose machine it is.

```sh
scripts/set-author avni        # switch the author: fabian | avni | arbi
scripts/set-author             # show who is active (author + committer)
```

`set-author` sets this clone's `git user.name` / `user.email` to the member's name and
GitHub noreply address, from [.githooks/team](.githooks/team). On the shared machine, the
committer was pinned once with `scripts/set-author --committer fabian` (it sets
`committer.name` / `committer.email`), so commits read *authored by Avni, committed by
Fabian*. On your own clone you can skip `--committer`. Author and committer are then both you.

Rules:

1. **Switch before you start**, not before you commit. Run `scripts/set-author <you>` when
   you sit down. Check `scripts/set-author` (no argument) when in doubt.
2. **Co-authors are automatic.** The `prepare-commit-msg` hook adds a `Co-authored-by` trailer
   for every member who is *not* the commit's author, never twice and never for the author.
3. **Never change the author of existing commits**: no `--reset-author`, `--author=…` on
   someone else's commit, `rebase --exec`, `filter-branch` or `filter-repo` to "fix" authors.
   A wrong author on an unpushed commit is fixed by its own author amending it. Ask the team first.
4. The `pre-commit` hook refuses any commit whose author or committer is not a GitHub
   noreply address.

**With Claude Code:** [.claude/settings.json](.claude/settings.json) has two hooks. At the
start of every session a `SessionStart` hook tells Claude to ask who is working. Claude then
runs `scripts/set-author <name>` and confirms the active author with you before the first
commit. A `PreToolUse` hook blocks `git commit` until `set-author` has run in that session.
The marker is `.git/hena-session-author` and is never committed. Claude Code adds no
co-author trailer of its own (`attribution` is empty).

## Branch workflow

`main` is always deployable. Nobody pushes directly to `main` after the initial skeleton.

1. Update and branch from `main`:
   ```sh
   git switch main && git pull
   git switch -c <name>/<short-topic>      # e.g. avni/red-flags, arbi/llm-quantities
   ```
2. Make sure the right author is active (`scripts/set-author`), then commit in small steps
   with clear messages (see below). The hook adds the `Co-authored-by` trailers for the
   rest of the team automatically.
3. Push and open a pull request:
   ```sh
   git push -u origin HEAD
   gh pr create --fill --base main
   ```
4. CI must be green (privacy scan, backend, frontend, pipeline, compose smoke test).
5. At least one teammate reviews. The repo owner merges by **fast-forward**
   (`git merge --ff-only`, then push), so every commit keeps its own author and the
   history stays linear. Rebase the branch on `main` first if it has moved.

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
