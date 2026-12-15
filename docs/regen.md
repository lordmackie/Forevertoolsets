# Regenerating outputs and the golden tests

Read this before running `tools/regen.py` or `tools/golden/`, or when one of them fails. Run from the repo, on Python 3.12.

## `tools/regen.py`: one command for every generated output

### Stages, in order

| Stage | What it does | Gate |
|---|---|---|
| `model` | Proves the Lua port equals the Python | `golden.py write` + `run_golden.lua`, and `gear_cap_check.py` |
| `weights` | `data.json`'s stat weights and weapon picks (the loop below) | — |
| `addon` | `gen_addon_data.mjs` | `addon_test.mjs` |
| `charts` | `run_charts.py --write` | — |

- `classes_check`, `item_fields_check` and `gear_rank_check` run first, as a gate. The first failing gate stops the run.
- `python tools/regen.py` runs all stages. `regen.py STAGE ...` or `--from STAGE` runs some. After `item_refresh.py apply`: `--from weights`.
- `--skip-lua` skips the Lua gates and leaves the stage unstamped.

### The weights stage

- It always starts from the committed weights and picks of the merge-base with `main` (`git show <merge-base>:site/gear/data.json`, the newer of `origin/main` and `main`), with the working tree's items. With no merge-base, or when the branch committed another item list (an item refresh), it starts from HEAD's.
- Each round: `stat_weights.py --write`, then `gear_weapons.py --current <that start> --seen <earlier #1 picks>`, then `wsim_tools.py write`.
  - The start's #1 pick stays unless beaten by more than 0.5%.
  - The start's #1 pick, and every #1 pick of the run's earlier rounds, is always simulated.
- It repeats until the picks and the weights are both unchanged from the previous round.
- On a circle, or after 5 rounds, it runs one more `stat_weights.py` pass on the final picks, so the published weights describe the published picks. It prints what circled or did not settle, and does not fail for it.
- Two runs from the same inputs (model, items, committed `data.json`) give byte-identical `data.json` and `Data/*.lua`. A run from another starting `data.json` can land slightly elsewhere, which is why it always starts from the merge-base's: a branch may commit regen output and regenerate again (ticket agent-review/12), and still starts where `main` does. On `main`, and on a branch that has not committed `data.json`, that is the same file as HEAD's.
- The whole stage takes about 6 minutes.

### The stamp and `--check`

- The committed stamp `tools/data/regen_stamp.json` holds each stage's input and output hashes (line endings ignored). A stage updates its entry only after its gate passed.
- `regen.py --check` fails, naming the stage, when any input or output changed since. It also runs `golden.py check` against the committed golden baseline, so any change to the model's output fails it until fixed or promoted.
- `--check --deep` also reruns the addon and charts stages and compares.
- `regen.py stamp` accepts the current files without running.
- `regen.py stamp` needs the owner's tap: `.claude/settings.json` makes Claude ask before running it, and before editing the stamp or that settings file. `golden.py promote` and `regen.py baseline` need no tap (agent-review/16): the ticket's `golden:` line, the scope check and CI bound a promote.

### For a refactor

1. Before the edit: `regen.py baseline`. It snapshots the charts, the Gear Finder and one-round weights (one round from HEAD) into the git-ignored `tools/golden/ref/`. The golden outputs need no snapshot: their baseline is committed.
2. After the edit: `regen.py --refactor`. It runs the golden check against the committed baseline, and the charts, weights and Gear Finder must equal the snapshots.

A run without `--refactor` rewrites `tools/golden/ref/` from the current Python (the Lua gate's input). The committed golden baseline changes only through `golden.py promote`.

## `tools/verify.py`: every gate, and the ticket's scope

| Command | What it does |
|---|---|
| `py tools/verify.py --set-ticket <folder>/<NN>` | Once per branch: the ticket the branch works on, stored in the local git setting `branch.<name>.ticket` (never committed). With none set, verify fails and says so. |
| `py tools/verify.py` | Quick mode: `ticket_check.py`, `regen.py --check`, `golden.py check`, `talents_check.py`, `run_golden.lua`, `classes_check`, `item_fields_check`, `addon_test`, `gear_rank_check.py` when `rank.js`, `gear_rank.py` or `data.json` changed, and the page snapshots when `site/` or their own inputs changed (below). Then the scope check. About a minute, plus about 25 s for the page snapshots. |
| `py tools/verify.py --full` | The same with `regen.py --check --deep`. |
| `py tools/verify.py --self-test` | The scope check on made-up diffs and tickets. Never touches `.scratch/`. |
| `py tools/pr_body.py` | Writes the pull request body to `.scratch/<folder>/reports/<NN>-pr-body.md` (below). `--self-test` is one of verify's gates. |
| `py tools/close_ticket.py <folder>/<NN> --pr <N>` | Closes a ticket once its pull request shows merged (agent-review/23): checks the merge with `gh`, runs `sync.py`, sets `Status: done (PR #N, merged <date>)`, takes its PRIORITY.md row out, fills Real and Missed in its review-log row, adds a Comments line, then runs `ticket_check.py` and puts every file back if that fails. `--real "<text>"` is required when the review had findings or more than one round; `--missed "<text>"` when the owner named something; `--no-pr "<reason>"` for a ticket with no pull request; `--dry-run` prints the edits. A batch ticket closes its members too. `--self-test` runs it on a made-up `.scratch/` in a temporary folder and is one of verify's gates, in CI too. |

- **What moved** is worked out against the merge-base with `main`, without rerunning anything: golden cases that differ in `tools/golden/baseline/outputs.jsonl.gz` (by class, spec and level), DPS Charts rows (by spec key), and `data.json`'s stat weights and weapon picks (by spec and level). When the page snapshots run, also the page views whose text changed, with the first changed line, and the screenshots that differ.
- **How much it moved** (agent-review/22), under each spec's line. Golden cases: one line per named result that moved (single-target, burst AoE and sustained AoE DPS, single-target and AoE TPS, HPS, time to out of mana), with the number of cases, their levels, the range of percent change and the largest move with its case name, for example `single-target DPS: 12 cases, levels 40-60, -2.1% to -5.0%; largest Warrior/dps/0/L60/fill/best 597.3 → 567.4 (-5.0%)`. Cases whose only change is in rotation text or the per-ability breakdown are counted on their own line; new and removed cases are counted with no percent; a move from 0 says "from 0". Chart rows: one line per changed value, old and new. Gear Finder: how many levels' weights changed and the largest single weight change; a changed #1 weapon pick by level with both item names; changes only in places 2 and 3 are counted. A line whose largest move is 20% or more ends with "(large)". This is information for the owner and the reviewers: it never fails verify, and scope stays the only gate.
- **Scope check.** Every move must be allowed by the ticket's (for a batch: the members' combined) `golden`, `charts`, `gear` or `pages` line. Every changed file (committed, staged, unstaged or untracked) must match a `files` glob, or be a generated file carrying an allowed move: the golden baseline, the chart arrays, `data.json`'s weights and picks, addon `Data/*.lua` (when one of its inputs changed), and `regen_stamp.json` (when any generated file changed). In `files`, `*` stays inside one folder; `**` crosses folders.
- **Report.** `.scratch/<folder>/reports/<NN>-verify.md` and a `.json` copy, rewritten each run: commit and tree, mode, each command with its exit code, what moved and by how much, anything out of scope, and a `Reviewers:` line picked from the changed paths (the lenses `review.py` runs, below). `pr_body.py` puts the Markdown into the pull request body. The per-case sizes (before, after, percent) are only in the `.json`, under `sizes`.
- **Cache.** A pass is remembered in `.git/verify-cache.json` against the exact file contents, the ticket and the mode, so the same tree is not checked twice. A full pass also covers quick. `--no-cache` reruns.
- **The hook.** `.claude/settings.json` runs `.claude/hooks/verify_gate.sh` before every Bash and PowerShell command. It does nothing unless the command contains `gh pr create` (full mode) or is a `gh pr edit` that sets the body. On `gh pr create` it blocks the command (exit 2) when verify fails, when anything is uncommitted, when there is no `review.py` report for the current commit (below), or when the body fails the body check. **Body check** (ticket agent-review/14): the body must come as a file (`--body-file`), holding exactly one ```` ```expected ```` fence equal to the ticket's block (the combined block for a batch); `--body` or no body file is blocked. A `gh pr edit` that sets the body (`--body-file`, `-F`, `--body`, `-b`) gets the body check only, not a full verify, since CI reruns on the push; other `gh pr edit` calls are not gated. Commits are not gated (ticket agent-review/12): local commits on a ticket branch are free checkpoints, and pushes are not gated either. Run `py tools/verify.py` whenever it helps; `--full` is required before `review.py`. The match is loose on purpose, so a commit message that mentions opening a pull request also trips it: put messages in a file (`git commit -F`). `git merge` is not caught, and nor is an unusual spelling of the command: CI (below) covers what slips past.

### Page snapshots: `tools/page_snapshot.mjs`

- Opens the site in headless Chromium through Playwright, served from disk (no server). Install once: `cd tools && npm ci && npx playwright install chromium`. Playwright is pinned in `tools/package.json` and `tools/package-lock.json`; `tools/node_modules/` is git-ignored. Without Playwright or Chromium the gate fails with that command.
- **Content.** Each view's text is hashed. Build Calculator: one FTS1 build code per case of `tools/golden/payloads.py` (fill talents, best gear) at levels 20, 40 and 60, loaded through the build code box, then Calculate; the Results panel is hashed (`calc/<spec key>/L<level>`). `calc/import` pastes a code into the import box by hand. DPS Charts: every list on the DPS, TPS and HPS tabs (`charts/<tab>/<list>`). The Gear Finder's content is `gear_snapshot.mjs`'s job (below).
- **Combined site** (`site/index.html`, this tree only): each tab loads its tool, no console errors, no failed requests, switching tabs keeps each tool's selections, and `#build-calculator` style links open their tab. Any failure fails the gate.
- **Pixels.** Each tool's default view, the three chart tabs, three calculator builds and two Gear Finder states, at 1280 and 390 wide, on the merge-base (a temporary git worktree) and on this tree, same Chromium, compared exactly. Changed ones go on a contact sheet, before and after side by side: `.scratch/<folder>/reports/<NN>-pages/index.html`, or `pages/` in CI's `verify-report` artifact. Pixel changes are listed in the report, never failed.
- Google Fonts are blocked on every run (same fallback font each time) and do not count as failed requests. Any other request outside the site is blocked and does.
- Nothing is stored: both sides are rendered fresh each run, about 25 s.
- **When it runs.** CI: always. Locally: when a changed file matches `PAGE_INPUTS` in `verify.py` (`site/**`, the snapshot tool and its package files, `payloads.py`, `items.py`, `classes.py`, `tools/data/*.json`).
- **Scope.** A view whose text changed must be allowed by the ticket's `pages` line (`docs/agents/issue-tracker.md`). A ticket that adds a page view or control adds its snapshot view in the same ticket.
- Run it alone: `node tools/page_snapshot.mjs --base main --out <folder>` (with no `--base`: this tree's content hashes and the combined-site checks only).

### CI on GitHub

- `.github/workflows/verify.yml` runs on every pull request into `main` (opened, new commits, reopened, or body edited), on `windows-latest`, like the PC that promotes the golden baseline. Python 3.12.10, Node LTS with Playwright's Chromium (`npm ci`, `npx playwright install chromium` in `tools/`), Lua 5.1 from `choco install lua`. Full git history, so the merge-base with `origin/main` works.
- Steps: `verify.py --self-test`, `ticket_check.py --self-test`, then `verify.py --ci`.
- `--ci` is full mode with no cache. It reads the Expected changes block from the pull request body (`$PR_BODY`), since `.scratch/` is not on GitHub, and skips `ticket_check.py`. The body must hold exactly one ```` ```expected ```` fence: the ticket's block, copied as is. No valid block fails the check, and so does a `lane: fast` block that breaks the fast-lane test (`docs/agents/issue-tracker.md`).
- The report goes to the job summary, with the block CI used at the top, and is uploaded as the `verify-report` run artifact (`.md`, `.json`, and the page snapshots' contact sheet in `pages/`). That copy is the one to trust.
- The job is read-only: `contents: read`, the plain `pull_request` trigger, and no promote, stamp or push.
- For a batch (`docs/agents/issue-tracker.md`) the body carries the members' combined block, as `ticket_check.py --batch-block` and the verify report print it.
- The block in the body: `pr_body.py` copies it from the ticket, and the hook blocks `gh pr create` and body-setting `gh pr edit` unless the body file's block equals the ticket's (ticket agent-review/14). A body edited on GitHub's page, or a command the hook does not catch, is not checked locally; the owner sees the block CI used before merging.

### The pull request body: `tools/pr_body.py`

- The agent writes one words file, `.scratch/<folder>/reports/<NN>-pr-words.md`: any leading lines (such as an attribution comment), then `## Summary` and `## What changes on the live site`. Both must be there with some text under them. Nothing about attribution is hard-coded.
- `py tools/pr_body.py` writes `.scratch/<folder>/reports/<NN>-pr-body.md`: the words file; `## Expected changes` with the ticket's fence (for a batch, the combined block); the verify report unchanged, with its `Reviewers:` line; the review report's `## Agent review` section; and the file given with `--footer`, if any. It never runs `gh`, so the hook still gates the command that opens the pull request.
- It refuses, naming each reason: anything uncommitted, a verify report that is not a full-mode pass for the current commit's tree, a review report not for the current commit or one that still blocks, or a body whose fence would not pass the hook's body check.
- After a new commit (a fix, a rebase): run it again, then `gh pr edit <n> --body-file <file>`. There is no update mode.
- `py tools/pr_body.py --self-test` runs it on made-up tickets and reports, and the hook's body check on made-up commands.

### The ruleset on `main`

- `.github/rulesets/main.json`: a pull request is required, the `verify` check must pass with the branch up to date with `main`, and force pushes and deleting `main` are blocked. No approvals are required (pull requests are opened under the owner's login, and GitHub won't let the author approve). The bypass list is empty, the owner included.
- It is a GitHub setting, applied from the file with `gh api` after the owner's tap (`gh api` calls on rulesets and branch protection are on the `ask` list):

  ```sh
  gh api -X POST repos/lordmackie/Forevertoolsets/rulesets --input .github/rulesets/main.json          # first time
  gh api -X PUT repos/lordmackie/Forevertoolsets/rulesets/<id> --input .github/rulesets/main.json      # after editing the file
  ```

- In an emergency the owner turns it off in GitHub (Settings, Rules, Rulesets, `main`, Enforcement: Disabled) and back on after.

## `tools/review.py`: agent reviewers and a verification pass

For what code can't judge: does the change match the grilled ticket, is the Lua a faithful port beyond the golden cases, are the modeling rules followed. Agents come after the coded checks and never override them.

| Command | What it does |
|---|---|
| `py tools/review.py` | Reviews the branch's current commit. Run it after `py tools/verify.py --full` passes and everything is committed, before `gh pr create`. A few minutes. |
| `py tools/review.py --owner-asked` | A fourth or later review of the same ticket. Only when the owner asks; it needs the owner's tap. |
| `py tools/review.py --waive F1 --reason "..."` | The owner waives a confirmed finding in the current commit's report. Needs the owner's tap; an agent never waives. |
| `py tools/review.py --waive-failed --reason "..."` | The owner waives a failed or incomplete review of the current commit. Needs the owner's tap. |
| `py tools/review.py --self-test` | The script's own checks on made-up findings. Starts no reviewer and costs nothing. |

- **When it runs.** Once before the pull request opens. If a confirmed finding leads to a fix, again on the fixed commit. At most three per ticket unless the owner asks for more (agent-review/21); each is a full review of the branch. The pull request hook needs a report for the exact commit, so after three reviews any new commit (a rebase, a small fix) needs the owner's go-ahead for `--owner-asked` before the pull request can open. Review last, once the branch is final.
- **It will not start** unless the tree is committed and clean, and `verify.py --full` passed on this exact tree (its pass cache, and the report on disk). If only a cached pass exists, run `verify.py --full --no-cache` to rewrite the report.
- **Lenses, picked by code from the changed paths** (`REVIEWERS` in `verify.py`; the highest tier wins):

  | Changed paths | Lenses |
  |---|---|
  | The model: `site/calc/py/*` (with `tables.json`), `addon/ForeverToolset/Model/*.lua`, `tools/stat_weights.py`, `tools/chart_builds.py`, `tools/calc_model.py`, `tools/wsim_tools.py`, `tools/gear_weapons.py`, `site/gear/stat_weights_sim.txt` | Ticket and scope, Python and Lua port, Modeling rules and regressions |
  | A page: `site/*/index.html`, `site/index.html`, `site/gear/rank.js`, `tools/gear_rank.py` | Ticket and scope, Modeling rules and regressions |
  | Anything else | Ticket and scope |

- **Each lens is its own headless `claude -p` run**, in parallel, read-only (Read, Grep, Glob), in a throwaway git worktree of the commit (`.review/`, git-ignored, deleted afterwards). Its brief is its agent file in `.claude/agents/` (`review-scope.md`, `review-port.md`, `review-modeling.md`), taken from the merge-base when it is there, so a branch can't soften its own reviewer. Its inputs are fixed: the ticket, the diff against the merge-base, the verify report, `CLAUDE.md` and the lens's rule files (Port: the addon skill's `references/lua-model-port.md`; Modeling: `.claude/rules/model.md` and the build-calculator skill). Nothing from the implementing thread.
- **Models and cost caps** (`--max-budget-usd`): Scope Sonnet $2, Port Sonnet $2, Modeling Fable $5 at medium effort (Opus if Fable is at its usage limit), verifier Opus $3. About $12 at most for a model ticket. A run that hits its cap is reported as "incomplete", never as "no findings".
- **Fable at its usage limit** (agent-review/25). When the Modeling run fails and its error reads as a usage limit ("limit" with "usage" or "reset"), `review.py` runs that lens once more on Opus, with the same brief, cap and effort. The report's headline and Runs table say so, and its Notes keep Fable's message. Any other failure, or a failed Opus run, stays failed and blocks.
- **Findings** come back as JSON (`--json-schema`): claim, severity and evidence (a file and line with its text, or a command and its output), at most 10 per lens. The script drops a finding with no evidence, a file cited without a line, or a file or line that does not exist. It merges findings that make the same claim or cite the same line of code (not of a Markdown rule file); a merged finding keeps every claim and all the evidence. Nothing is counted or voted on.
- **The verifier** (`review-verify.md`, Opus) checks each finding in the same worktree. Its shell allows only `py tools/*`, `node tools/*`, `lua`/`luajit` and `git diff/show/log`. It marks each finding confirmed, disproven (with its reason) or unsettled. A finding it gives no verdict for stays unsettled.
- **Report.** `.scratch/<folder>/reports/<NN>-review.md` and `.json`, next to the verify report: unsettled first, then confirmed, then disproven with reasons, then what the script dropped, then each run's model, status and cost. It says whether it blocks the pull request, and why. Its last section is the "Agent review" text for the pull request body.
- **Sign-in.** The reviewers use the Claude CLI on the PC (`claude`, signed in once with `claude auth login`). They run locally only: CI stays `verify.py --ci`, with no agents.
- **Failed reviews.** No CLI, not signed in, or a cost cap: the report says "review failed: <reason>" or "incomplete" for that lens or the verifier. Such a report blocks (below). A run that failed or was incomplete does not count toward the three reviews per ticket.

### Blocking (ticket agent-review/17)

Shadow mode ended with agent-review/17, after three reviewed tickets in a row with no false confirmed finding and nothing missed.

- **What blocks.** The current commit's report blocks the pull request while it has a confirmed finding the owner has not waived, or while the review failed, or a lens or the verifier was incomplete or failed, and the owner has not waived that. `review.py` then exits 1 and prints each reason. The `gh pr create` hook (`verify.py --hook`) reads the same report and blocks with the same reasons, naming each finding. A missing report, or one for another commit, also blocks.
- **What never blocks.** Unsettled and disproven findings. Unsettled ones go to the owner in the pull request body.
- **Clearing a confirmed finding.** If it contradicts the ticket's Decisions, its Expected changes or `CLAUDE.md`, the agent fixes it and runs another review without asking. If the agent judges the change intended, it stops and sends the owner the finding with a choice: waive or fix. If the same finding is confirmed again after a fix aimed at it, the agent stops and asks the owner at once (waive, or how to fix) instead of using another review; a new finding of the same kind is a new finding. If the third review still confirms a finding, the agent stops and asks the owner: waive, or a fourth review (`--owner-asked`).
- **Waivers.** `--waive` and `--waive-failed` write the waiver, its reason and the date into the current commit's review JSON and Markdown report, and print whether the report still blocks. Both are on the `ask` list in `.claude/settings.json`, so they always need the owner's tap, and so does a hand edit of a `*-review.json` report. The implementing agent never waives. A waiver belongs to its report: a new commit needs a new review, and a finding that comes back is waived again. Locally this is a nudge, not proof: the reports are git-ignored and CI does not check them.
- **`SHADOW_LENSES`** in `review.py` is empty. A lens listed there still runs and reports, but its confirmed findings do not block. A lens that gives 2 false confirmed findings goes back there by a small ticket.
- **Review log.** `review.py` adds or updates the ticket's row in `.scratch/agent-review/review-log.md` (git-ignored; the old shadow log, renamed). The row says which model the Modeling lens ran on: `modeling (fable)`, or `modeling (opus, Fable limit)` after a fallback. After the merge `tools/close_ticket.py` fills in how many findings were real (`0 of 0` by itself after one clean round; otherwise the agent's `--real`) and anything missed within the lenses ("none named" unless the owner says otherwise; ticket agent-review/13), and adds the ticket's Comments line pointing to its row. If the owner later says more, the agent updates the row by hand.

## Golden tests for the model

### What is committed

- The baseline is in `tools/golden/baseline/`:
  - `outputs.jsonl.gz`: every case's output, gzip -9 with header mtime 0.
  - `meta.json`: the sha256 of the payloads, and the case count.
- The payloads are not committed. They are rebuilt from tracked data and code only (`payloads.py`, `chart_builds.py`, the chart gear, `items.json`, `talents.json`, `classes.json`), never from the model.
- The reference also holds a `chart-row` case per DPS Charts spec: its chart build and gear through `engine.evaluate`, exactly as `tools/run_charts.py` calls it, raw values. So both checks guard the published charts.

### Commands

| Command | What it does |
|---|---|
| `python tools/golden/golden.py check` | Rebuilds the payloads, unpacks the baseline into the git-ignored `tools/golden/ref/`, runs `site/calc/py`. Must report 0 different for a refactor (bit-identical). Works in a fresh clone with nothing written first. |
| `python tools/golden/golden.py promote` | Runs the model and makes its outputs the new baseline. Python 3.12 only. |
| `python tools/golden/golden.py write` | Only records the current outputs into `ref/`. |
| `luajit tools/golden/run_golden.lua [Class ...]` | Checks the Lua port against `ref/`. After `check` that is the baseline; after `write` or `promote` it is the current Python. |

- If the payloads' fingerprint differs from `meta.json`, `check` stops with one message: "payload inputs changed since the baseline, so re-promote".
- Run `promote` on purpose, in the same commit as an intended model or data change, so the refresh shows in review as a changed `.gz`. Nothing runs it automatically.
- All three `golden.py` commands take `--src DIR` to run another copy of the model instead of `site/calc/py`, for example the version from before a change, to see what it moved. `check --src` still compares with the committed baseline. `promote --src` would make that copy's outputs the baseline.
- `run_golden.lua` loads the model files in the order of `ForeverToolset.toc`'s `Data\ModelData.lua` and `Model\*.lua` lines.

### Lua for the checks

- LuaJIT is Lua 5.1, like WoW. Mac: `brew install luajit`.
- Windows: Lua 5.1 from `choco install lua`, Node from `choco install nodejs-lts`, with `LUA` pointing at that `lua.exe`, and Python 3.12+.
- More in the `wow-forever-addon` skill's client reference.

## Other checks (no game needed)

- `node tools/addon_test.mjs`: the addon's lists equal the site's for every spec, level and faction; the FTS1 export decodes with the site's decoder.
- `node tools/classes_check.mjs`: class and spec tables in JS and Lua equal `tools/data/classes.json`.
- `py tools/talents_check.py`: every talent the Python model, the Lua model and `tools/chart_builds.py` name exists in `site/calc/talents.json`, and chart-build ranks are within its max rank. A talent renamed or removed in the trees must change in the model and the chart builds in the same ticket.
- `node tools/item_fields_check.mjs`: item field names in JS equal `tools/data/item_fields.json`; every row has a valid length.
- `node tools/gear_snapshot.mjs > before.json` before touching the Gear Finder page, then diff a second run. The output must be identical.
