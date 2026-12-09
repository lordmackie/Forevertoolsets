# CLAUDE.md

## What this is

The WoW Forever Toolset: a static website with three tools, plus an in-game addon.

- Vercel serves `site/` as-is. There is no build step and no package manager.
- One model (`site/calc/py`, Python) produces every number: the Build Calculator's results, the DPS Charts, the Gear Finder's stat weights and weapon picks, and the addon's Lua port.
- Offline tooling and checks live in `tools/`. Terms are defined in `GLOSSARY.md`.

| Folder | What it is | Load this skill before working on it |
|---|---|---|
| `site/gear/` | Gear Finder (ranking in `rank.js`, data in `data.json`) | `gear-finder` |
| `site/calc/`, `site/calc/py/` | Build Calculator and the model | `build-calculator` |
| `site/charts/` | DPS Charts (numbers are generated arrays in `index.html`) | `dps-charts` |
| `addon/ForeverToolset/` | In-game addon, personal use, outside the site | `wow-forever-addon` |
| anything, before committing or publishing | | `forever-toolset-workflow` |

## Publishing

- The flow is: ticket, grilling with the owner, implement, verify, agent review, pull request. The owner's input is the grilling and the merge. The tool and Toolset artifacts are an optional spot check, only when the owner asks. The steps are in the `forever-toolset-workflow` skill.
- Pushing to `main`, or merging a pull request into it, deploys the public site (forevertoolsets.vercel.app) immediately.
- A ruleset on `main` blocks direct pushes: changes go in by pull request, and merging needs the green `verify` check (`.github/workflows/verify.yml`). Nobody bypasses it. Turning it off in an emergency is the owner's call, in GitHub's Settings page.
- Commit, push the ticket branch and open the pull request without asking once verify and the agent review pass. The owner merges, by pressing Merge on the pull request on GitHub: the merge is the deploy. Run `gh pr merge` only when the owner asks for it in the chat (it keeps its Allow tap), never on your own. Once the pull request shows merged, sync and close the ticket without being asked (the workflow skill's "After the pull request opens").
- Before pushing, say what will change on the live site.

## If you change this, do that

| Change | Required |
|---|---|
| Anything in `site/calc/py` | Mirror it in `addon/ForeverToolset/Model/*.lua` (same names, same operand order). Then run `python tools/regen.py`. Update the calculator's "How it works" notes and the README. |
| A model change meant to alter numbers | Run `python tools/golden/golden.py promote` on purpose, in the same commit. Nothing runs it automatically. |
| A refactor (numbers must not move) | `python tools/regen.py baseline` before the edit, `python tools/regen.py --refactor` after. Data files stay byte-identical. |
| A new model module or data file | Add its on-disk name to `site/calc/py/manifest.json`. |
| A model data table | Edit `site/calc/py/tables.json` only. Never copy a table into `Model/*.lua`. |
| `site/gear/data.json`, `rank.js`, `site/calc/talents.json` or the model's JSON | `node tools/gen_addon_data.mjs`, then `node tools/addon_test.mjs`. `addon/ForeverToolset/Data/*.lua` is generated: never edit it by hand. |
| `site/gear/rank.js` or `tools/gear_rank.py` | They must agree: `python tools/gear_rank_check.py` reports 0 differ. `rank.js` is the source of truth. |
| The Gear Finder page | `node tools/gear_snapshot.mjs > before.json` first. A second run after the change must be identical unless a ranking change is intended. |
| A page view or control added to a tool | Add its snapshot view to `tools/page_snapshot.mjs` in the same ticket. A ticket that changes page text lists the views in its `pages:` line. |
| Class or spec tables | Change `tools/data/classes.json` first, then the inline copies. `node tools/classes_check.mjs` must pass. |
| Item row layouts | Change `tools/data/item_fields.json`, then the field maps. `node tools/item_fields_check.mjs` must pass. Read item fields by name, never by number. Item order in `data.json` matters. |
| Item stats refreshed from Wowhead | `python tools/regen.py --from weights`. |
| Level-60 results moved | `python tools/regen.py charts`, then check the charts page's "How these numbers were made" section. |
| Tool behaviour | Update `README.md`. It lives at the repo root and must never be inside `site/`. |

## Commands

Use Python 3.12 or newer (`python3` on the Mac, `py` on Windows); 3.11 gives different sums. The Lua checks need LuaJIT or Lua 5.1, and Node. The page snapshots need Playwright's Chromium, once: `cd tools && npm ci && npx playwright install chromium`.

```sh
python3 -m http.server -d site 8000   # pages fetch their data, so serve over HTTP; open http://localhost:8000/#build-calculator
python tools/regen.py                 # every generated output, with its gates; `regen.py STAGE` or `--from STAGE` for part
python tools/regen.py --check         # fails, naming the stage, if anything generated is out of date
python tools/verify.py                # every gate plus the ticket's scope check; a hook runs it before each PR
python tools/review.py                # agent reviewers and a verifier on the committed branch, before the PR; confirmed findings block it
python tools/pr_body.py               # the PR body, to a file, from the ticket and both reports; pass it to gh with --body-file
python tools/sync.py                  # fetch, fast-forward main, delete merged local branches; at the start of a ticket and after a merge
```

On a new branch, set its ticket once: `python tools/verify.py --set-ticket <folder>/<NN>`. `gh pr create` is blocked until full verify passes and everything is committed; commits are not gated. See `docs/regen.md`.

Stages, in order: `model`, `weights`, `addon`, `charts`. The first failing gate stops the run. Read `docs/regen.md` before running a stage on its own, when a gate fails, or for the golden tests.

## Modeling rules (every tool)

- Source priority: Blizzard's official notes (patch notes, hotfix notes, blue posts) win. Then Wowhead's live WoW Forever data, over other third-party sources; its Forever tooltips usually match the in-game ones.
- Use WoW Forever's own numbers wherever they differ from Classic. Where Forever publishes nothing, or no difference can be found, assume Classic's formulas, coefficients and hit tables until shown otherwise.
- foreverchanges.pro collects the notes, but its "Found in the game" lines and unposted client builds are its own datamining, not official.
- Comments in the model mark values taken from the notes over Wowhead.
- Self-buffs and the spec's own debuffs only. No raid buffs, other players' debuffs or consumables.
- Mana, Rage, Energy, health and cooldowns are always limited.
- Stacking multipliers, including talent damage and threat bonuses, are additive unless the effect says otherwise.
- Only abilities the build knows at its level are used: highest available rank, talent abilities only if taken.
- Downranking: a rank keeps full spell power for 17 levels after it is learned, then loses 5% per level.
- Pets: Hunters use a Cat. Warlocks use the Succubus, or the Imp before level 20.
- Survival Hunters are melee in single target unless their ranged rotation does more.
- PvE only. Ignore PvP builds.

## Writing and working with the owner

- User-facing text (README, page explanations) is plain, short sentences for players. Keep that style, and update the explanations when behaviour changes.
- When you strongly disagree with the owner's assertion, argue the case with evidence instead of agreeing.

## Tickets, labels and domain docs

- The tickets in `.scratch/` are the owner's todo list. New work starts as a ticket there, then gets a grilling session with the owner (`mattpocock-skills:grilling`) before any work begins. The one exception is a fast-lane ticket (`lane: fast`): it cannot change the site, the addon or the guard rails, so the agent writes its Decisions and skips the grilling. Threads may draft tickets ahead of their grilling, and drafted tickets may be grilled together in one message. The steps, drafting and the fast-lane test are in `docs/agents/issue-tracker.md`.
- Tickets and specs are local markdown under `.scratch/<feature>/` (git-ignored). See `docs/agents/issue-tracker.md`.
- Each ticket has a `Status:` line. See `docs/agents/triage-labels.md`.
- Vocabulary comes from `GLOSSARY.md`; decisions are recorded in `docs/adr/`. See `docs/agents/domain.md`.
