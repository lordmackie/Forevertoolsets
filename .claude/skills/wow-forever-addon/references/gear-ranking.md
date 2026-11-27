# Gear ranking and the build code

## Pipeline
1. `site/gear/data.json` (items, per-spec stat weights at levels 10/20/…/60, `wsim` simulated weapon picks).
2. `site/gear/rank.js` → `GearRank.rankRows(D, specKey, level, faction, inclNoSrc)` returns, per row (`Head … Ranged`, with `Rings`, `Trinkets`, `Weapon`, `Off Hand`), the full ordered pool of `[score, item]`, plus `ohMode` (`normal`/`dual`/`twohand`), `weaponNotes` (plain text), weights, armor tiers. The page (`site/gear/index.html`) only renders `rows[r].slice(0,3)`.
3. `node tools/gen_addon_data.mjs` → `addon/ForeverToolset/Data/`:
   - `Rank_<Class>.lua`: per spec and faction (1 Alliance, 2 Horde), strings `"from-to|mode(n/d/t)|noteIds|Row:id,id,...|..."` for levels 10–60, top 10, identical consecutive levels merged. Each file starts with `if ns.loadClass ~= "<CLASS>" then return end` so only the player's class stays in memory.
   - `Items.lua`: `[id] = "name\tslot\ttype\treq\tquality\tfaction\tclassMask\tflags\tsource\tstats\tspeed"` (stats `k=v,...`; speed from data.json's item `speed` field, weapons only, which equals `site/calc/items.json`'s speed).
   - `Specs.lua` (weights per level, precomputed with `GearRank.weightsAt`), `RankMeta.lua` (notes, row list, top N), `Talents.lua` (from `site/calc/talents.json`), `ModelData.lua` (ranks/learn/rankcast and `tables.json`'s engine/model/heal tables for the model; `null` → `false`, numbers in JS shortest round-trip form so Lua reads identical doubles).
   Data ≈ 4.8 MB total; generator is deterministic.
4. `Ranking.lua` decodes lazily (caches): `R.Item(id)`, `R.Weights(spec, L)`, `R.Lists(spec, L, faction)`, `R.Rank(id, st)` → `{row, pos, score, pct of #1, why}`, `R.Describe`.

Ranks come from the list order (authoritative, from JS). Scores in Lua are only for "% of #1" display (summation order may differ from JS by ulps — irrelevant there).

## Tests
- `node tools/addon_test.mjs`: loads the generated data + `Ranking.lua` + `Export.lua` in standalone Lua and checks every list (28 specs × 51 levels × 2 factions × 15 rows = 42,840) against `rank.js`; decodes the export with the site's own `b64d` (extracted from `site/calc/index.html`); checks base64url incl. UTF-8.
- `node tools/gear_snapshot.mjs`: runs the page script in a Node `vm` with a fake DOM and hashes every render (spec × level × faction × source filter = 8,568). Run before and after editing `site/gear/index.html` or `rank.js`; outputs must be byte-identical unless a ranking change is intended.

## Spec guess
Tree with the most points (points per tree computed by mapping talent names to `Talents.lua` trees, not via the trait group API) → spec whose `spec` name equals the tree name; Druid "Feral Combat" → `feral-dps-druid`. Overrides: `/fts spec <key>|auto`, the window's spec button (left: next, right: auto), `/fts role dps|tank|heal|auto`. Calculator role from spec role (`tank`→tank, `heal`→heal, else dps), must be in the class's `ROLES`.

## FTS1 build code
`"FTS1." .. base64url_nopad(JSON{c = lowercase class, r = role, t = {siteTalentName = rank}, g = {siteSlot = itemID}, x = {...}})` — same as `buildCode()`/`loadcode` in `site/calc/index.html`; the site ignores `x`. Site slots: `Head, Neck, Shoulder, Back, Chest, Wrist, Hands, Waist, Legs, Feet, Finger 1, Finger 2, Trinket 1, Trinket 2, Main Hand, Off Hand, Ranged` = inventory slots 1,2,3,15,5,9,10,6,7,8,11,12,13,14,16,17,18. Gear IDs must be numbers (the site's `byId` Map is keyed by number). Talent names unknown to the site are dropped and listed as a note. The calculator's level is `9 + points`, so the addon warns when that differs from `UnitLevel`. `x.res` carries the addon's own DPS for comparison.
