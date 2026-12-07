# Simulated weapon picks (`wsim`)

The #1 melee weapon for the 12 specs whose weapons swing is picked by simulation in the calculator's model. `data.json` `wsim` holds the best 3 combinations per spec and level 10–60, stored as item positions in `items`.

Rerun after any model change that can move weapon choice, and after the stat weights change.

## The normal way

`python tools/regen.py --from weights` does the steps below together with the weights loop, and the gates. See `docs/regen.md`.

## By hand

1. `python tools/gear_weapons.py <out wsim.json>` runs the search (`--data`, `--model` to point elsewhere). Talents: the chart builds (`tools/chart_builds.py`) cut to each level's points in tree order.
2. `python tools/wsim_tools.py compare site/gear/data.json <out>` shows what moves.
3. `python tools/wsim_tools.py write site/gear/data.json <out> site/gear/data.json` stores it. Only `wsim` changes, and the file stays byte-identical otherwise.
4. Regenerate the addon data: `node tools/gen_addon_data.mjs`.

## The 0.5% margin (owner's decision)

- The current #1 pick stays #1 unless a challenger beats it by more than 0.5% in sim DPS (threat for tanks), so near-ties don't flip between runs. Example: Feral tank 46, 368.4 vs 368.5.
- "Current" is row 1 of `--current`'s `wsim` (default `--data`). `regen.py` passes HEAD's.
- The current pick is always simulated while it is still an item, even when it falls outside the top 8/10 by score. Only when it is no longer an item does the plain best win.
  - Reason: Feral tank 46/50's held picks dropped out of the top 10 every other round and flipped.
- Within one run of the stage, every weapon that has been #1 in any round so far is simulated too (`--seen`, kept by `regen.py`).
  - Reason: Feral tank 50's Thorium Greatmace beat the held Taran Icebreaker by 0.52%, then fell out of the top 10 under the weights it caused.
- Rows 2-3 stay in damage order.

## Known "not settled" cases

Arms Warrior 30 and Beast Mastery 30 stay listed as "not settled". Their swaps carry no hit or expertise (Tusken Helm vs Veteran's Chain Helm, and Talisman of Arathor vs Worgenbane Talisman), and the output is the same every run. See model-fixes ticket 10.
