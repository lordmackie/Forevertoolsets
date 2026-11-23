# ForeverToolset in-game addon — plan and status

Status as of 2026-11-22. Original plan approved in session; this copy is updated with what was actually done.

## Goal

Inside WoW Forever: read the logged-in character's talents and gear automatically; show how each equipped item ranks against the Gear Finder (character panel, item tooltips, `/fts` window); port the Build Calculator's DPS math to Lua; export the character as the site's `FTS1.` build code so in-game numbers can be cross-checked on the website. Personal use only.

User choices: personal use; all three displays (panel, tooltip, window); spec guessed from talents with an override; port the DPS math to Lua *and* keep an export for cross-comparison; addon and tooling live in this repo outside `site/`.

## Milestones

### M1 — Skeleton + API probe — DONE
TOC (`## Interface: 16001`), `Core.lua`, `Probe.lua` (`/fts probe`), `tools/deploy.sh`. Probe on the user's level-32 Horde Mage confirmed the API facts in `client-and-apis.md`. All 53 Mage talent names match `site/calc/talents.json` exactly. **Other classes' talent names are not yet verified** (ask the user to `/fts probe` on another class when porting it).

### M2 — Character reading + FTS1 export + window — DONE
`Character.lua` (trait-API talents → site names, gear by slot, spec guess: tree with most points, Druid Feral → feral-dps; `/fts spec`, `/fts role` overrides), `Export.lua` (JSON + base64url, `x` block with version/level/spec/unspent and, if available, the addon's own `res`), `UI/Window.lua` Build code tab. User confirmed the window works.

### M3 — Gear ranking — DONE
Ranking moved from `site/gear/index.html render()` into `site/gear/rank.js` (page output proven identical over 8,568 renders and in Chrome). `tools/gen_addon_data.mjs` writes top-10 per row for every spec × level 10–60 × faction; `addon_test.mjs` proves all 42,840 lists equal the site. Panel, tooltip line and Gear tab work in game (user screenshots).

### M4 — Python cleanup + golden harness — DONE (scoped down)
`engine.calculate(payload, debug=True)` added (output otherwise unchanged); dead code removed (`caster_rotation`, `LAST`, shadowed `FN`, unused `random` import). Golden reference: 5,373 runs (`tools/golden/`). **Deliberately not done:** the full "explicit ctx" refactor — a mirror of the existing structure turned out easier to compare, and the golden runs show no hidden-state leakage between calls.

### M5 — Lua model port, first classes — DONE for Mage and Priest
`Model/{Py,Lp,Core,Engine,Priest,Mage}.lua`, `Calc.lua`, DPS tab (`/fts dps`). Golden: 1,194 Mage/Priest runs bit-identical. The user's real Mage (from the probe) gives identical Lua and Python results. User confirmed the DPS tab in game.

### M6 — Remaining classes — NEXT
Order (simplest pipeline reuse first): **Warlock** → Rogue → Hunter → Warrior → Druid → Shaman → Paladin (ret60/tank60) → healers (`heal.py`, HPS) → tank threat (engine tank path, `TANK_DMG`).
For each: follow `lua-model-port.md`, reach 0 golden failures, add the file to the TOC and the runner's file list, ask the user to `/fts probe` on that class to confirm talent names, then check the DPS tab in game.
Notes per class:
- Warlock: uses `mana_budget`'s Life Tap act and health budget (`hp_budget`), Curse of the Elements option (`WL_COE`), pets (Succubus/Imp).
- Rogue: no LP; energy model; option recursion (`_snd`, `expose`).
- Hunter: `rot_mana` with fixed cast times, melee path, pet; `hcost`/`HUNTER_COST`; chart-mode pool rule for Survival in Engine already ported.
- Warrior / Bear: `lp_alloc` (already ported in Core), Rage (`RAGE_C`), dual-wield fixed-point loop, `TANK_DMG` side channel for tanks.
- Druid: three sub-models (caster/cat/bear) and the `RESHIFT` path (Engine side already ported).
- Shaman: totem combos, `mana_limit` (ported), tank path (Rockbiter).
- Paladin: `paladin()`/`paladin_tps()` import ret60/tank60 and rewrite their module constants via `apply_level` — port as two Lua modules with an explicit apply step.
- Healers: `heal.py` (`H.stats`, `H.SPECS`, `best_rotation` LP, `oom`); Engine's heal block is still marked `unported = "heal"`.
- Tanks: Engine returns `unported = "tank"` before DPS; port the tank block of `engine.calculate` when the first tank class lands.

### Later / optional
- Site: if a pasted code has `x.res`, show "addon vs site" deltas in the Build code panel.
- README section for the addon (not yet written; CLAUDE.md has the developer notes).
- Publishing (BigWigsMods/packager supports Forever) — only if the user wants to share it.

## Verification commands
```
node tools/addon_test.mjs                    # rankings + export vs site (LUA=luajit if needed)
python3 tools/golden/golden.py check         # Python model unchanged vs reference
luajit tools/golden/run_golden.lua [Class]   # Lua port vs reference
node tools/gear_snapshot.mjs > x.json        # Gear Finder page renders (diff two runs)
```
