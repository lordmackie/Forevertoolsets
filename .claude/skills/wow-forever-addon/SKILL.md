---
name: wow-forever-addon
description: How the ForeverToolset in-game WoW Forever addon (addon/ForeverToolset) is built, tested and extended — client/API facts for WoW Forever (Interface 16001, Midnight-engine APIs, C_Traits talents), the Gear Finder ranking pipeline from site data to generated Lua, the function-for-function Lua port of the Build Calculator's Python DPS model, golden tests, and how the port was done (M6 is complete: every class, tank and healer). Use this whenever working on the addon, porting another class/role (Warlock, Rogue, Hunter, Warrior, Druid, Shaman, Paladin, healers, tank threat) to Lua, changing site/calc/py or site/gear data that the addon mirrors, debugging the addon in game, reading the probe/SavedVariables, or anything about WoW Forever addon APIs, TOC files or in-game DPS — even if the user just says "continue M6", "port the next class", or "the addon shows wrong numbers".
---

# WoW Forever addon (ForeverToolset)

The addon brings the website's tools into the game: Gear Finder ranks (character panel, item tooltips, `/fts` window), an `FTS1.` build-code export for the website's Build Calculator, and the calculator's own DPS math ported to Lua (DPS tab). It is personal-use (not published).

Read the reference that matches the task — they hold the detail:
- `references/plan.md` — the milestones, what is done, what is next (start here when resuming).
- `references/client-and-apis.md` — WoW Forever client facts, the APIs that work (verified in game) and the ones that don't, install/dev loop, probe.
- `references/lua-model-port.md` — how the DPS model port works and the **step-by-step recipe for porting a class** (M6), with the Python→Lua pitfalls.
- `references/gear-ranking.md` — how rankings and the build code are produced and checked.

## Map of the code

```
site/gear/rank.js            Gear Finder ranking (GearRank.rankRows), shared by the page AND the generator
site/calc/py/*.py.txt        the Build Calculator model (Python, runs in Pyodide on the site) — the source of truth
tools/gen_addon_data.mjs     site JSON -> addon/ForeverToolset/Data/*.lua (generated, never hand-edit)
tools/addon_test.mjs/.lua    addon rankings == site for every spec/level/faction; export decodes with the site decoder
tools/gear_snapshot.mjs      hashes 8,568 Gear Finder page renders (diff before/after touching the page)
tools/golden/                golden.py (Python reference outputs), run_golden.lua (Lua port vs reference), payloads.py
tools/deploy.sh              symlinks the addon into /Applications/World of Warcraft/_forever_/Interface/AddOns/ (Mac)
tools/deploy.ps1             same on Windows (junction into C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\)
addon/ForeverToolset/
  Core.lua Character.lua Ranking.lua Export.lua Calc.lua Probe.lua UI/{Window,Panel,Tooltip}.lua
  Model/{Py,Lp,Core,Engine,Heal}.lua + one file per class   the Lua port (Mage, Priest, Warlock, Rogue, Hunter,
                              Warrior, Shaman, Druid, Paladin; Ret60/Tank60 = ret60.py/tank60.py, Heal = heal.py)
  Data/*.lua                  generated: Items, Specs, Talents, Rank_<Class>, RankMeta, ModelData
```

## Ground rules (why they matter)

- **The site is the source of truth; the addon mirrors it.** Rankings come from the site's own `rank.js`, the DPS from a line-by-line port of `site/calc/py`. If you change the Python model or the site data, regenerate (`node tools/gen_addon_data.mjs`) and mirror the change in `Model/*.lua`, or the game and the website will disagree.
- **Prove equality, don't eyeball it.** Every change has a test that compares against the site: `node tools/addon_test.mjs`, `python3 tools/golden/golden.py check`, `luajit tools/golden/run_golden.lua`. A port is done when the golden runner reports 0 failures for that class (it has been bit-identical so far — worst relative difference 0).
- **Record the Python reference before touching the Python.** `golden.py write` captures today's outputs; after a Python refactor `golden.py check` must say 0 different. If a change is *meant* to alter numbers, regenerate the reference deliberately and note it (and the DPS Charts arrays in `site/charts/index.html` may need regenerating — see CLAUDE.md).
- **`site/` is the live website** (Vercel serves it as-is). Addon and tooling live outside it. Nothing is committed unless the user asks.
- **Verify in game through the probe, not guesses.** Forever runs a modern engine with vanilla data; several "obvious" Classic APIs do not exist. `/fts probe` + `/reload` writes results to SavedVariables that you can read from disk (see client reference).

## Common tasks

| Task | Do |
|---|---|
| Resume work | Read `references/plan.md`; run the three test commands to confirm a green baseline. |
| Change the model (any class) | Mirror the Python change in `Model/*.lua` using the rules in `references/lua-model-port.md`; golden must stay at 0 real failures. |
| Site data changed | `node tools/gen_addon_data.mjs`, then `node tools/addon_test.mjs` (set `LUA=luajit` if `lua` is missing). |
| Touch the Gear Finder page | `node tools/gear_snapshot.mjs > before.json` first; after the change a second run must be identical. |
| Install / update in game | `tools/deploy.sh` (Mac) or `tools\deploy.ps1` (Windows) once (link); Lua edits need `/reload`; a new or renamed `.toc` needs a full client restart; adding files to the TOC may also need one. |
| Check something in the live client | Add it to `Probe.lua`, user runs `/fts probe` then `/reload`, read `_forever_/WTF/Account/<account>/SavedVariables/ForeverToolset.lua` (run it with `dofile` in a small Lua script — `lua -e` has no `arg`). |
