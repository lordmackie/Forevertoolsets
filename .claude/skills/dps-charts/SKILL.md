---
name: dps-charts
description: The owner's design decisions for the DPS Charts (site/charts) — how every spec is ranked on single-target, burst AoE and sustained AoE DPS, plus the TPS and healer charts; fight length, buffs, resources, pets, Hunter/Druid exceptions, and how outside tier lists are used. Use this whenever changing, regenerating or explaining the charts, or when the model changes level-60 results.
---

# DPS Charts: standing design decisions

Follow `forever-toolset-workflow` for review and publishing. The numbers are hard-coded arrays (`D`, `HD`, `TD`) in `site/charts/index.html`, generated from the calculator model in chart mode.

## Regenerating the numbers

- Run `python tools/regen.py charts`, or `python tools/run_charts.py --write`. The second replaces the page's three array lines in place and reminds you to check the explanation when a number changed. Without `--write` it prints `D`, `HD` and `TD` in the page's row order.
- It asks the model through `engine.evaluate`: each chart spec's own rotation, chart mode, `survival_ranged=True`.
- The golden tests' `chart-row` cases check exactly these calls, so `golden.py check` and `run_golden.lua` cover the published numbers.
- Everything it needs is in the repo:
  - the 28 chart builds: `tools/chart_builds.py`, checked against `tools/data/talents9.json`;
  - the chart gear: `tools/data/chart_gear60.json`.
- The chart gear is the Gear Finder's level-60 best in slot, with one change: Combat Rogue's main hand is Grand Marshal's Right Hand Blade, chosen by a chart-mode weapon search with the patch-notes model.
- To redo that search: `python tools/gear_weapons.py <out.json> --chart` (level 60, chart mode; Paladin tanks use Seal of Fury in every mode).
- The original exported files (`builds.py`, `bis60.json`, `bis60-nov23.json`, `talents9.json`) stay unedited in `E:\Claude\Forever Tool Set`. The repo copies reproduce the charts byte for byte.
- When this was checked, the committed model reproduced the published charts (all rows but two 1-point roundings), so differences after a model change are the change itself.

## What is ranked

- Every spec's level-60 build, using our own builds and the Gear Finder's best-in-slot gear.
- **Don't change the charts' spec builds for now.** The owner plans to review them later.
- Ranking is on output only (no utility).

## Fight rules

- Self-buffs and the spec's own debuffs only. No raid buffs, other players' debuffs or consumables: these are general-use numbers, not raid rankings.
- Single target: a 2-minute fight. AoE: a shorter fight than 2 minutes.
- Mana, other resources and health are limited, with no heals from others (this matters for Warlock Life Tap).
- Best case: every ability and cooldown is ready at the pull (keep Recklessness despite its 30-minute cooldown).
- Pets count: Hunter pets are included; Warlocks use the Succubus.

## AoE charts

- Two charts: **Burst AoE** (one pull, starting at full mana) and **Sustained AoE** (pull after pull). Sustained may be deleted later, since drinking between pulls is standard. The calculator shows sustained too.
- Each spec's AoE uses the same style of rotation as its single target, with exceptions:
  - Survival Hunter is a melee spec (no melee weaving for any Hunter), but goes ranged, in single target too, when that is truly better (owner's decision: after Serpent Sting gained 25% of ranged attack power, the level-60 Survival build did more at range).
  - A Feral Druid leaving Cat Form to cast in AoE is acceptable, but re-entering Cat Form costs mana and must be counted.

## Threat and healing charts

- TPS charts (single target and AoE) only for specs that can actually tank, using the same builds; rotations may change for threat. Enhancement Shaman stays in (it can act as a tank). Paladin tanks use Seal of Fury.
- Healer charts: HPS and time until out of mana, both with maximum-output rotations; single-target healing only (best case: only the tank needs heals), no group healing.

## Outside sources

- External tier lists and sims (Wowhead, MythicSim) are used only to find flaws in our model. Ignore differences explained by their raid buffs or gear.
- Source priority is in `CLAUDE.md`: Blizzard's official notes override everything; after them, Wowhead is the most credible WoW Forever source.
- Confirmed in game: Righteous Fury is Wowhead spell 25780 (+80% all threat since the Dec 7 notes, was 33%; +90% Holy); spell 407627 (mana when healed) doesn't seem to be in the game.
