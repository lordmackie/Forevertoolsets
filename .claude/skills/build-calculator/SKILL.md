---
name: build-calculator
description: The owner's design decisions for the Build Calculator (site/calc, model in site/calc/py) — what it calculates, level and target rules, role-first rotations, AoE rotation choice, the build-code debug button, and how rotation choices are reviewed against Wowhead's WoW Forever guides. Use this whenever changing the calculator or its Python model, checking a rotation, debugging a user's build code (FTS1.…), or reviewing a spec against a guide.
---

# Build Calculator: standing design decisions

Formerly the "DPS Calculator"; renamed because it determines more than DPS. Follow `forever-toolset-workflow` for review and publishing.

## What it does

- Pick class, talents (Wowhead-style trees), gear from the Gear Finder's item list, and role (DPS / Tank / Healer).
- Calculates the character sheet and DPS for every role; TPS only for the tank role, HPS only for the healer role.
- Level = 9 + talent points spent (no talents → level 9), up to 51 points = level 60. Empty gear slots count as empty.
- Has a build-code button (`FTS1.` + base64 JSON) so the owner can send the exact build; decode it to reproduce their result.

## Fight rules

- Calculate against one (or several, for AoE) **elite of the build's own level**, not a higher-level boss. (The DPS Charts use a level-63 boss instead: `engine.evaluate(..., mode='chart')`.)
- Only use spells, abilities and ranks the build has at its level; talent-taught abilities only if that talent is taken.
- Builds play their role first, even when calculating DPS: tanks play for threat and survivability. Paladin tanks use Seal of Fury (its Judgement taunts).
- Single target, burst AoE and sustained AoE each pick the class's best rotation on their own.
  - Switching forms is fine (a Feral Cat may shift out to Hurricane a pack), but re-entering Cat Form costs mana and is charged once per pull.
  - A Survival Hunter may go ranged for AoE, and in single target when ranged does more (owner's decision).

## Reviewing rotations against guides

- Reference: Wowhead's WoW Forever **leveling guide**, one per spec. Ignore PvP builds.
- Only rotation selection is being evaluated. Assume our math is correct unless there is clear evidence of a bug.
- If our choices beat the guide's, that's fine: keep them.
- Players' feedback is welcome, but check the claim against Blizzard's official notes first, then Wowhead's Forever data (talent and spell tooltips), before changing the model. Outdated Wowhead spell pages exist (for example an Arcane Blast page with a 3-minute cooldown).

## Model changes

- Mirror every model change in the addon's Lua port (see the `wow-forever-addon` skill).
- The Gear Finder's stat weights and weapon picks, the addon data and the DPS Charts all run on this model. After a change that can move damage, threat or healing, run `python tools/regen.py` (see `docs/regen.md`); the Gear Finder data, addon data and charts it rewrites go in the same pull request.
- Keep the calculator page's "How it works" notes and the README in step.
