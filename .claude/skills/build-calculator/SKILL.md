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

- Calculate against one (or several, for AoE) **elite of the build's own level**, not a higher-level boss. (The DPS Charts use a level-63 boss instead — that's `engine.evaluate(..., mode='chart')`.)
- Only use spells, abilities and ranks the build has at its level; talent-taught abilities only if that talent is taken.
- Builds play their role first, even when calculating DPS: tanks play for threat and survivability. Paladin tanks use Seal of Fury (its Judgement taunts).
- Single target, burst AoE and sustained AoE each pick the class's best rotation on their own. Switching forms is fine (a Feral Cat may shift out to Hurricane a pack), but re-entering Cat Form costs mana and is charged once per pull. A Survival Hunter may go ranged for AoE, and in single target when ranged does more (owner's decision, Nov 23, 2026).

## Reviewing rotations against guides

- Reference: Wowhead's WoW Forever **leveling guide**, one per spec. Ignore PvP builds.
- Only rotation selection is being evaluated. Assume our math is correct unless there is clear evidence of a bug.
- If our choices beat the guide's, that's fine — keep them.
- Players' feedback is welcome, but check the claim against Blizzard's official notes first, then Wowhead's Forever data (talent/spell tooltips), before changing the model; outdated Wowhead spell pages exist (e.g. an Arcane Blast page with a 3-minute cooldown).

## Model changes

- After any change, check level-60 chart results (the DPS Charts' arrays may need regenerating) and keep the calculator page's "How it works" notes and the README in step.
- If the in-game addon is present, mirror model changes in its Lua port (see the `wow-forever-addon` skill and CLAUDE.md).
- The Gear Finder's stat weights and simulated weapon picks run on this model (since Nov 25, 2026). After a change that can move damage, threat or healing, rerun them as the `gear-finder` skill describes (`python tools/stat_weights.py`, then the weapon picks, repeated until the weapon picks settle) and publish the Gear Finder too.
