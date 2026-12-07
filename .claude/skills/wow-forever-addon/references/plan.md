# ForeverToolset in-game addon — goal and open work

The build history (milestones M1 to M6, with what each delivered) is in this file's git history.

## Goal

Inside WoW Forever: read the logged-in character's talents and gear automatically; show how each equipped item ranks against the Gear Finder (character panel, item tooltips, `/fts` window); run the Build Calculator's math in Lua; export the character as the site's `FTS1.` build code so in-game numbers can be cross-checked on the website. Personal use only.

User choices: personal use; all three displays (panel, tooltip, window); spec guessed from talents with an override; port the DPS math to Lua *and* keep an export for cross-comparison; addon and tooling live in this repo outside `site/`.

## Status

All milestones are done. Every class is ported, with threat for the four tank specs and healing for the five healer specs. The golden runner checks every case, none skipped. The DPS tab (`/fts dps`) shows threat (tanks) or healing and mana (healers) as a second row of columns.

**Deliberately not done:** the full "explicit ctx" refactor of the Python model. A mirror of the existing structure turned out easier to compare, and the golden runs show no hidden-state leakage between calls.

## Still to do in game

- `/fts probe` on each class to confirm its talent names match `site/calc/talents.json`. Only Mage is verified (all 53 names). Ask the user to probe another class when working on it.
- Compare `/fts dps` with the website through the Build code tab. Mage and Paladin have been checked in game; the other classes have not.

## Notes per class (as ported)

- Paladin: `Model/Ret60.lua`, `Model/Tank60.lua` (module constants as tables; `apply_level` rewrites them in place from the level-60 originals), `Model/Paladin.lua` (`paladin`, `paladin_tps`).
- Warlock: uses `mana_budget`'s Life Tap act and health budget (`hp_budget`), Curse of the Elements option (`WL_COE`), pets (Succubus/Imp).
- Rogue: no LP; energy model; option recursion (`_snd`, `expose`).
- Hunter: `rot_mana` with fixed cast times, melee path, pet; `hcost`/`HUNTER_COST`; the chart-mode pool rule for Survival is in Engine.
- Warrior / Bear: `lp_alloc` (in Core), Rage (`RAGE_C`), dual-wield fixed-point loop, `TANK_DMG` side channel for tanks.
- Druid: three sub-models (caster/cat/bear) and the `RESHIFT` path (Engine side).
- Shaman: totem combos, `mana_limit`, tank path (Rockbiter).
- Healers: every spec's spell list is in `H.SPECS` (Discipline tries two lists: with and without keeping Power Word: Shield up).
- Tanks: Paladin, Warrior, Druid and Shaman threat functions are in `E.TANK_FN`.

## Later / optional

- Site: if a pasted code has `x.res`, show "addon vs site" deltas in the Build code panel.
- README section for the addon (not yet written).
- Publishing (BigWigsMods/packager supports Forever), only if the user wants to share it.

## Verification commands

```
node tools/addon_test.mjs                    # rankings + export vs site (LUA=luajit if needed)
python3 tools/golden/golden.py check         # Python model unchanged vs the committed baseline
luajit tools/golden/run_golden.lua [Class]   # Lua port vs reference (Windows: "C:\Program Files (x86)\Lua\5.1\lua.exe")
node tools/gear_snapshot.mjs > x.json        # Gear Finder page renders (diff two runs)
```
