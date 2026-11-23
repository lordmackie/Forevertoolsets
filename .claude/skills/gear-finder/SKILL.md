---
name: gear-finder
description: The owner's design decisions for the Leveling Gear Finder (site/gear) — item source, armor and weapon rules, simulated stat weights per spec, and level coverage. Use this whenever changing the Gear Finder's rankings, data, stat weights or page, or answering why it picked an item.
---

# Gear Finder: standing design decisions

The WoW Forever Leveling Gear Finder: pick class, spec and level; it ranks the best items per slot. Follow `forever-toolset-workflow` for review and publishing. The ranking code is `site/gear/rank.js` (shared with the in-game addon — see CLAUDE.md before touching it).

## Rules

- Items come **only** from Wowhead's WoW Forever gear table, covering every class, every spec, and levels 10–60.
- Each class wears its highest armor type where available (Paladins mail, then plate — never leather; Mages cloth).
- Stat weights come from a simulation for every spec, so gear fits the spec's role: tanks get tankier gear, damage dealers more damage. The simulations are `forever_sim.txt` / `paladin_sim.txt` (reference code, not run by the site).
- Weapons:
  - Dual-wield specs (e.g. Fury Warrior) prioritize one-handers and wear the #1 and #2 picks together, with no off-hand item.
  - Specs using two-handers get no off-hand (left blank).
- The #1 melee weapon for the 12 specs whose weapons swing is picked by simulation in the calculator's model (`data.json` `wsim`: the best 3 combinations per spec and level 10–60). Rerun it after any model change that can move weapon choice:
  1. `python tools/wsim_run.py site/calc/py site/gear/data.json <out wsim.json>` runs the original `gf_weapons.py`, with `bis.py` and the chart builds (`builds.py`), from `E:\Claude\Forever Tool Set`. It patches only their cloud folder paths, in a copy; leave the originals unedited.
  2. `python tools/wsim_tools.py compare site/gear/data.json <out>` shows what moves.
  3. `python tools/wsim_tools.py write site/gear/data.json <out> site/gear/data.json` stores it. Only `wsim` changes, and the file stays byte-identical otherwise.
  4. Then regenerate the addon data (`node tools/gen_addon_data.mjs`).
  - On Nov 23, 2026 the Nov 21 model (commit `1d664a8`) reproduced every stored #1 pick (top 3 in 603 of 612 spec/levels).
