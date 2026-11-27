# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

The WoW Forever Toolset: a static website (served by Vercel from `site/` as-is, no build step, no package manager, no tests) with three tools — Gear Finder, Build Calculator, DPS Charts. `README.md` is the user-facing documentation and lives outside the site; keep it in sync when tool behavior changes.

Per the README, this repo is the published mirror: changes are normally made and checked in each tool's private copy first, then merged into the private Toolset copy, then pushed here.

## Running locally

Pages `fetch()` their data, so they must be served over HTTP (not `file://`):

```sh
python3 -m http.server -d site 8000   # then open http://localhost:8000/#build-calculator
```

The calculator's Python model can also be run directly under CPython, through `tools/calc_model.py` (it copies the files `site/calc/py/manifest.json` lists to a temp folder, `*.py.txt` as `.py`, and imports them):

```sh
python -c "import sys,json; sys.path.insert(0,'tools'); import calc_model as CM; E,_,_=CM.load(); print(E.calculate(json.dumps({'cls':'Mage','talents':{},'gear':[],'role':'dps'})))"
```

`payload` is `{cls, talents: {talentName: rank}, gear: [{slot, equip, type, stats, speed}], role: 'dps'|'tank'|'healer'}` — the same JSON `calc/index.html` builds in `calculate()`. Use this to check a model change before trying it in the browser.

## Architecture

- **`site/index.html`** — shell page: a tab strip that lazily creates one `<iframe>` per tool (`data-src`) and keeps it alive. Active tab is synced to `location.hash` (`#gear-finder`, `#build-calculator`, `#dps-charts`) and `localStorage['toolset-tab']`.
- **Item rows** — items are compact arrays on disk in two layouts: `data.json`'s `items` (the *gear* layout) and `site/calc/items.json` (the *calc* layout). Both are listed once in `tools/data/item_fields.json`, and code reads them by field name, never by number: `it[F.speed]` (JS, `GearRank.F` in `rank.js`), `it[IF.stats]` (`calc/index.html`), `it[G.equip]` / `row[C.stats]` (Python, `tools/items.py`, which also has `speed_of`, `sig_of`, `gear_entry` = an item row as the model's gear input, and `copy_to_calc`). The gear layout's `speed` is present only on weapons. Changing a layout means changing the JSON, then `F` / `IF` to match: `node tools/item_fields_check.mjs` must pass. The addon reads its own packed strings through `Ranking.Item`, already by name. The data files stay byte-identical under refactors.
- **Class and spec tables** — what each class can wear and wield (`oneHand`, `twoHand`, ranged, relic, shield, dual wield, armor by level), its class bit, the calculator's roles per class, and the 28 specs (class, chart label, **Gear Finder role**, dual-wield or two-hand) have one hand-written source: `tools/data/classes.json` (specs in DPS Charts order). Python reads it through `tools/classes.py` (`gear_rank.py`, `golden/payloads.py`, `run_charts.py`'s chart rows, `gear_weapons.py`, `stat_weights_sim.txt`'s roles). The copies in `site/gear/rank.js`, `site/calc/index.html` (lower-case class names, including its `armorOK`) and `addon/ForeverToolset/Ranking.lua` (`CLASS_BIT`) stay inline, because each tool folder is published on its own; `node tools/classes_check.mjs` checks them, and `data.json`'s spec `cls`/`role`, against the JSON. Change the JSON first, then the copies. The model's own spec tables (`engine.SPECS`, `TANK`, `HEALER`, `heal.SPECS`) are not part of it.
- **`site/gear/`** — Gear Finder. All logic is client-side JS in `index.html` over `data.json` (keys: `ranks`, `specs` with per-level stat weights, `items`, icon sprite info, `wsim` = simulated weapon picks, stored as item positions in `items`, so item order matters). `stat_weights_sim.txt` is the Python stat-weight simulation that produces every spec's weights by running the Build Calculator's model (`site/calc/py`, loaded through `tools/calc_model.py`) on each spec wearing the finder's own picks; rerun it after any model change. It is linked from the page as reference code and is **not executed** by the site; rerun it with `python tools/stat_weights.py [--write]`. Python tooling around the Gear Finder: `tools/gear_rank.py` (the only Python copy of `rank.js`; `python tools/gear_rank_check.py` must report 0 differ after changing either), `tools/gear_weapons.py` (the simulated weapon picks, `wsim`), `tools/wsim_tools.py` (compare/store them), `tools/item_refresh.py` (refresh item stats in `data.json` and `site/calc/items.json` from Wowhead's live tooltips: `fetch`, `compare`, `apply`).
- **`site/calc/`** — Build Calculator. `index.html` handles talents/gear UI (`talents.json`, `items.json`, read by field name: `it[IF.equip]`), then boots Pyodide from `pyo/` (stdlib is shipped base64 in `python_stdlib.zip.b64.txt` via a fetch override), fetches `py/manifest.json` and then every file it lists in parallel, writes them into the Pyodide FS at `/calc` (`*.py.txt` as `.py`, other files under their own name), and calls `engine.calculate(payload)`. Adding a new Python module or data file means adding its on-disk name to `site/calc/py/manifest.json`, the one list of the model's files: `boot()` and `tools/calc_model.load` (every offline tool, `golden.py` included) both read it, and `calc_model.load` raises if the folder and the manifest disagree.
- **`site/calc/py/`** — the model, shared by the calculator and the DPS Charts:
  - `engine.py` — entry point. **`engine.evaluate(cls, talents, gear_profile, spec=None, role, mode, results, survival_ranged)` is the model's only interface**: it alone sets the model's module state (level = 9 + talent points, max 60; talents, builds, gear, fight mode, tank damage), so callers never touch `model` globals. Name a `spec` for *own rotation* (that spec's rotation: the DPS Charts, stat weights, weapon search), or only a class for *best rotation* (every rotation in `SPECS[cls]`, best per result: the calculator). `results` picks single target, burst AoE, sustained AoE, threat, healing (fewer is faster). `engine.calculate(payload)` is the calculator's thin adapter over it (payload in, JSON for the page out), and also builds the character sheet and rotation names. Terms: `GLOSSARY.md`.
  - `model.py` — all 28 specs: one function per class (`warrior`, `mage`, …, in `FN`) taking `(key, target)` where target is `'boss'`, `'aoe'`, `'aoe_sus'`, `'elite1'`, `'elite1_sus'`, returning `(dps, breakdown)`. Spell ranks/level gating come from `ranks.json`, `learn.json`, `rankcast.json` (`R()`, `K()`). Rotations are allocated with a small LP (`lp.py`, a scipy-free `linprog` replacement so it runs in Pyodide). Mana/resource limits, downranking and talent-gated abilities live here.
  - `ret60.py`, `tank60.py` — detailed Paladin Retribution/Protection models that `model.py` imports lazily for Paladins.
  - `heal.py` — healer HPS and time-to-OOM.
  - Fight mode (`evaluate(mode=...)`, stored as `model.MODE`): `'elite'` (calculator default: one elite of your level) vs `'chart'` (DPS Charts: level-63 raid boss). The DPS Charts also pass `survival_ranged=True` (Survival may use its ranged rotation where it does more); the Gear Finder's tools don't. Paladin tanks use Seal of Fury once learned in both modes.
  - The Gear Finder's stat weights (`stat_weights_sim.txt`) and simulated weapon picks (`tools/gear_weapons.py`) also run on this model in `'elite'` mode, so a model change can move them: rerun both (see the `gear-finder` skill).
- **`site/charts/`** — DPS Charts. The numbers are **hard-coded arrays** (`D`, `HD`, `TD`) in `index.html`'s script, produced offline in chart mode at level 60 by `python tools/run_charts.py` (chart builds in `tools/chart_builds.py`, chart gear in `tools/data/chart_gear60.json`). After a model change that affects level-60 results, regenerate them with `python tools/regen.py charts` (or `run_charts.py --write`, which replaces the three array lines in place) and check the "How these numbers were made" section.
- **Regenerating outputs: `tools/regen.py`** — one command for every generated output, run from the repo on Python 3.12. Stages in order: `model` (gate: the Lua port equals the Python, via `golden.py write` + `run_golden.lua`), `weights` (`data.json`'s stat weights and weapon picks: `stat_weights.py --write`, `gear_weapons.py`, `wsim_tools.py write`, repeated until no #1 pick changes or the picks circle, at most 5 rounds), `addon` (`gen_addon_data.mjs`, gate `addon_test.mjs`), `charts` (`run_charts.py --write`). `classes_check`, `item_fields_check` and `gear_rank_check` run first as a gate; the first failing gate stops the run. `python tools/regen.py` runs all, `regen.py STAGE ...` or `--from STAGE` some (after `item_refresh.py apply`: `--from weights`). The committed stamp `tools/data/regen_stamp.json` holds each stage's input and output hashes (line endings ignored); a stage updates its entry only after its gate passed. `regen.py --check` fails, naming the stage, when any input or output changed since; `--check --deep` also reruns the addon and charts stages and compares. `regen.py stamp` accepts the current files without running. For a refactor: `regen.py baseline` before the edit (golden reference + charts and Gear Finder snapshots in `tools/golden/ref/`), then `regen.py --refactor` (golden check, charts and Gear Finder must equal the baseline). The weights stage isn't perfectly repeatable (where picks circle, another run moves a few weight sets), so run it only when its inputs changed. `--skip-lua` skips the Lua gates and leaves the stage unstamped. A run without `--refactor` rewrites the golden reference from the current Python, so take the baseline again before the next refactor.

## In-game addon (`addon/ForeverToolset/`, outside `site/`)

WoW Forever addon (client `wowf`, `## Interface: 16001`, modern Midnight-engine API: `C_Traits` talents, `C_Item`, `TooltipDataProcessor`; no Classic `GetTalentInfo`/`OnTooltipSetItem`). **For any addon work, use the `wow-forever-addon` project skill (`.claude/skills/wow-forever-addon/`)** — it has the plan and status (`references/plan.md`), verified client APIs, and the recipe for porting the remaining classes. Background research is in `reports/` and `research_notes/` (including the review for porting the Python model to Lua).

- `addon/ForeverToolset/Data/*.lua` is **generated** — never edit by hand. Regenerate after any change to `site/gear/data.json`, `site/gear/rank.js` or `site/calc/talents.json`: `node tools/gen_addon_data.mjs`.
- The Gear Finder's ranking lives in `site/gear/rank.js` (`GearRank.rankRows`), shared by the page and the generator, so in-game ranks equal the site's.
- Tests (no game needed): `node tools/addon_test.mjs` (addon lists == site for every spec/level/faction; FTS1 export decodes with the site's decoder). `node tools/classes_check.mjs` (class and spec tables in JS and Lua == `tools/data/classes.json`). `node tools/item_fields_check.mjs` (item field names in JS == `tools/data/item_fields.json`; every row has a valid length). `node tools/gear_snapshot.mjs > before.json` before touching the Gear Finder page, then diff a second run — output must be identical.
- `addon/ForeverToolset/Model/*.lua` is a **function-for-function Lua port** of `site/calc/py` (same names, same operand order, Python module globals as fields of `ns.Model`). `Model/Py.lua` reproduces the Python behaviour it depends on: truthiness of 0, `dict.get` defaults, insertion-ordered dicts (`Py.od`/`Py.set`/`Py.items`), first-wins `max`, stable sorts, CPython's compensated `sum()`. All nine classes are ported (`M.FN[cls]`, one file per class), with threat for the four tank specs (`E.TANK_FN`) and healing for the five healer specs (`ns.Heal.SPECS`); `res.unported` remains only as a guard. **Any change to `site/calc/py` must be mirrored in `Model/*.lua`.**
- Golden tests for the model: `python3 tools/golden/golden.py write` records reference outputs (`tools/golden/ref/`, git-ignored) from `site/calc/py` — do this **before** changing the Python (`python tools/regen.py baseline` does it, with the charts and Gear Finder snapshots); `python3 tools/golden/golden.py check` must then report 0 different for a refactor (bit-identical). `luajit tools/golden/run_golden.lua [Class ...]` checks the Lua port against the same reference, loading the model files in the order of `ForeverToolset.toc`'s `Data\ModelData.lua` and `Model\*.lua` lines (LuaJIT = Lua 5.1, like WoW; `brew install luajit`; on Windows Lua 5.1 from `choco install lua`, Node from `choco install nodejs-lts` with `LUA` pointing at that `lua.exe`, and Python 3.12+, see the skill's client reference). `engine.calculate(payload, debug=True)` adds every candidate rotation's raw totals for these comparisons. The reference also holds a `chart-row` case per DPS Charts spec (its chart build and gear through `engine.evaluate` exactly as `tools/run_charts.py` calls it, raw values), so both checks guard the published charts.
- Install for development: `tools/deploy.sh` symlinks the addon into `/Applications/World of Warcraft/_forever_/Interface/AddOns/` (Mac); `tools\deploy.ps1` makes a junction in `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\` (Windows). Lua edits need `/reload`; a new or renamed `.toc` needs a full client restart.
- In-game verification loop: `/fts probe` then `/reload` writes API results to `_forever_/WTF/Account/<account>/SavedVariables/ForeverToolset.lua`, which can be read from disk.

## Modeling rules (apply to every tool)

- WoW Forever values first: Blizzard's official patch/hotfix notes take absolute priority; Wowhead's live Forever data for everything the notes don't state (and over other third-party sources); Classic formulas, coefficients and hit tables only where Forever publishes nothing. Comments in the model mark values taken from the notes over Wowhead.
- Self-buffs and the spec's own debuffs only — no raid buffs, other players' debuffs, or consumables.
- Mana, Rage, Energy, health and cooldowns are always limited.
- Talent damage/threat bonuses are additive unless the talent says otherwise.
- Only abilities the build knows at its level are used (highest available rank; talent abilities only if taken). Downranking: a rank keeps full spell power for 17 levels after it is learned, then loses 5% per level.
- Pets: Hunters use a Cat; Warlocks the Succubus (Imp before 20). Survival Hunters are melee in single target unless their ranged rotation does more (owner's decision, Nov 23, 2026, after Serpent Sting gained attack power).

User-facing text (README, page explanations) is written in plain, short sentences for players; keep that style and update the explanatory sections when behavior changes.

## Agent skills

### Issue tracker

Issues live as local markdown files under `.scratch/<feature>/` (git-ignored, so they stay off the public mirror). See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`), recorded as a `Status:` line in each issue file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
