# Stat weights

Every spec's weights come from the Build Calculator's model. The simulation is `site/gear/stat_weights_sim.txt`, published as reference code and not run by the site; its docstring explains the method in plain words. It loads the model through `tools/calc_model.py` (shared with the weapon search) and calls it only through `engine.evaluate` (the spec's own rotation, elite mode, Survival stays melee).

## Method

Per spec and level 10/20/.../60:

- **Talents:** the chart build (`tools/chart_builds.py`) cut to L-9 points in tree order.
- **Gear:** what the finder shows (`gear_rank.rank_rows`, simulated #1 weapons included).
- **Slopes:** each stat is moved -2, -1, +1, +2 steps, and the median of the four one-step slopes counts, so a rotation switch next to the character's stats can't distort it.
- **Anchor:** weights are relative to the anchor: melee Strength/Agility, casters spell power, healers +healing, tanks Stamina.
- **Iteration:** picks and weights are iterated until they agree (blend 50/50; at most 12 rounds).
  - A loop of picks (a circle) publishes the mean of the circle's weight sets, each distinct set counted once (sets equal at 3 decimals are the same), so the result doesn't depend on where the circle was entered (owner's decision).
  - 12 rounds with no repeat publish the mean of the last 4 and are listed as "not settled".

## What is measured (owner's decisions)

- **Damage specs:** the calculator's single-target DPS against one elite of your level, 2 minutes, mana limited (90%) + survival (10%).
  - Enhancement Shaman is measured with mana that never runs out (melee first; with the mana limit Intellect beat Strength only through more Earth Shocks).
- **Healers:** 70% max HPS, 20% one 60-second pull at half output then drinking (Classic drinks by level), 10% survival.
- **Tanks:** 40% threat, 60% survival.
  - At level 60 that survival is 1/3 time-to-die and 2/3 hits in a row (`SHARES_TANK_60`). Reason: geared avoidance at 60 made 1% Dodge worth 5-7.5 Stamina; now 2.2-4.2, about the old sim's 3.
- **Survival** = half time-to-die against an elite (the launch formula), half hits in a row you can take (health and armor).
- Feral Druid keeps caster weights at level 10 (Bear Form played for damage doesn't beat Wrath before Cat Form at 20).
- Casters' Intellect/Spirit above spell power at 60, and Marksmanship's Intellect (Careful Aim + mana), were reviewed and kept.

## Capped stats: hit and expertise (owner's decisions)

- Hit and expertise only. They are hard caps. Mana stats, defense's crit part, the cast-time floor and the white-crit cap stay linear.
- **The cap from gear** is `engine.gear_cap(cls, talents, spec)`: the elite of your level (melee/ranged miss 5%, spells 3%, dodge 5% for expertise), minus talent hit.
  - One hit cap per spec: the highest table its damage uses. A table talents already cover gives none. Healers have none.
  - It is mirrored in Lua and checked by `tools/gear_cap_check.py`.
- **Two weights per capped stat:** below the cap (`hit`, the slope from cap-2 to the cap) and above it (`hit_over`, cap to cap+2). Both are measured on the dressed set with only that stat moved.
- **Stored in `data.json`:** `specs[k].cap[L]`, and `specs[k].capset[L]` (the set's hit and expertise, and each row's measured item: the #1 pick, the simulated weapon, the #1 ring and trinket).
- **Ranking, one pass:** an item's hit counts at the below-cap weight up to its row's room, and the rest at `_over`.
  - room = cap - (set total - that row's item).
  - Between levels the amounts interpolate like the weights; the cap is the lower stored level's; the room is rounded to 2 decimals.
  - `rank.js` (`capAt`/`roomAt`/`score`), `gear_rank.py` and `Ranking.lua` (`R.Score`/`R.Room`) agree exactly (`gear_rank_check.py`, `addon_test.mjs`). The rooms are generated into the addon's `Data/Specs.lua`.
- The addon's "X% of #1" uses the published set, not the player's gear.
- Capped stats skip the circle mean: in a circle they come from the state whose picks sort first.
- `settle` blends the stored set 50/50 between rounds and, with a cap, checks every round whether the dressed set reproduces itself.
- The page shows, for example, "hit 15.3 per 1% up to 5% from gear, then 0".

## Rerunning

- The normal way: `python tools/regen.py weights` (or `--from weights`). It runs the weights and the weapon picks as one loop, because each depends on the other: the picks' candidate weapons come from the score, and the character wears the simulated weapons. See `docs/regen.md` for the loop's rules.
- On its own, to test:
  - `python tools/stat_weights.py` writes `stat_weights.json` and `stat_weights_rounds.json` to the current folder. `--specs` and `--levels` test a few.
  - `python tools/stat_weights.py --write` replaces `specs` in `site/gear/data.json`. Everything else, and every unchanged weight set, stays byte-identical.
  - It takes about a minute.
- The weights must be rerun after any model change in `site/calc/py` (as part of a full `python tools/regen.py`) and after an item refresh (`--from weights`).
- Two runs from the same inputs give byte-identical `data.json` and addon data. A run from another starting `data.json` can land slightly elsewhere.
