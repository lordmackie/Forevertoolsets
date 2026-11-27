# ForeverToolset in-game addon — plan and status

Status as of 2026-11-24. Original plan approved in session; this copy is updated with what was actually done.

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

### M6 — Remaining classes — DONE (2026-11-24; Paladin checked in game, the others not yet)
**Paladin — DONE (2026-11-23, not yet checked in game):** `Model/Ret60.lua`, `Model/Tank60.lua` (module constants as tables, `apply_level` rewrites them in place from the level-60 originals), `Model/Paladin.lua` (`paladin`, `paladin_tps`), the engine's tank block (`E.TANK_FN`, `res.tps`, `debug.tank`) and `Model/Heal.lua` (shared heal.py part + Holy Paladin; engine HPS block, `res.hps`, `debug.heal`). Golden: all 597 Paladin runs (dps, tank, heal; elite and chart) bit-identical; the runner now checks tank and heal payloads. `/fts dps` shows TPS and HPS as note lines under the DPS columns (a proper layout is still to do). Still to do: `/fts probe` on a Paladin to confirm talent names, check `/fts dps` vs the website.
**All other classes — DONE (2026-11-24, not yet checked in game):** `Model/{Warlock,Rogue,Hunter,Warrior,Shaman,Druid}.lua`, tank threat for Warrior, Druid (Bear) and Shaman (`E.TANK_FN`), and the Priest (Holy, Discipline), Shaman and Druid healer spell lists in `Model/Heal.lua`. Golden: all 5,373 runs checked, none skipped; every number matches (see `lua-model-port.md` for the expected last-bit `exp` differences ; the sheet-text case from the test Lua's C runtime was fixed in `Py.f1`, Nov 27, 2026). The DPS tab shows threat (tanks) or healing and mana (healers) as a second row of columns.
Still to do in game: `/fts probe` on each class to confirm its talent names (only Mage is verified), and compare `/fts dps` with the website through the Build code tab.
Notes per class (as ported):
- Warlock: uses `mana_budget`'s Life Tap act and health budget (`hp_budget`), Curse of the Elements option (`WL_COE`), pets (Succubus/Imp).
- Rogue: no LP; energy model; option recursion (`_snd`, `expose`).
- Hunter: `rot_mana` with fixed cast times, melee path, pet; `hcost`/`HUNTER_COST`; chart-mode pool rule for Survival in Engine already ported.
- Warrior / Bear: `lp_alloc` (already ported in Core), Rage (`RAGE_C`), dual-wield fixed-point loop, `TANK_DMG` side channel for tanks.
- Druid: three sub-models (caster/cat/bear) and the `RESHIFT` path (Engine side already ported).
- Shaman: totem combos, `mana_limit` (ported), tank path (Rockbiter).
- Healers: every spec's spell list is in `H.SPECS` (Discipline tries two lists: with and without keeping Power Word: Shield up).
- Tanks: Paladin, Warrior, Druid and Shaman threat functions are in `E.TANK_FN`.

### Later / optional
- Site: if a pasted code has `x.res`, show "addon vs site" deltas in the Build code panel.
- README section for the addon (not yet written; CLAUDE.md has the developer notes).
- Publishing (BigWigsMods/packager supports Forever) — only if the user wants to share it.

## Verification commands
```
node tools/addon_test.mjs                    # rankings + export vs site (LUA=luajit if needed)
python3 tools/golden/golden.py check         # Python model unchanged vs reference
luajit tools/golden/run_golden.lua [Class]   # Lua port vs reference (Windows: "C:\Program Files (x86)\Lua\5.1\lua.exe")
node tools/gear_snapshot.mjs > x.json        # Gear Finder page renders (diff two runs)
```
