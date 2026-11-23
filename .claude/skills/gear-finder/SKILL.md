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
