---
name: gear-finder
description: The owner's design decisions for the Leveling Gear Finder (site/gear) — item source, armor and weapon rules, simulated stat weights per spec, capped stats, simulated weapon picks, and level coverage. Use this whenever changing the Gear Finder's rankings, data, stat weights or page, refreshing items after a patch, or answering why it picked an item.
---

# Gear Finder: standing design decisions

The WoW Forever Leveling Gear Finder: pick class, spec and level; it ranks the best items per slot. Follow `forever-toolset-workflow` for review and publishing.

Read the reference that matches the task:

- `references/stat-weights.md`: how each spec's stat weights are measured, the capped stats (hit and expertise), and how to rerun them.
- `references/weapon-picks.md`: the simulated #1 weapons (`wsim`), the 0.5% margin, and how to rerun them.
- `references/item-refresh.md`: refreshing item stats from Wowhead after a patch.

## Rules

- **Items** come **only** from Wowhead's WoW Forever gear table, covering every class, every spec, and levels 10–60.
- **Armor.** Each class wears its highest armor type where available (Paladins mail, then plate, never leather; Mages cloth).
  - **Except healers (owner's decision):** every spec with the Healer role wears whatever scores best among the armor types its class can use, even a Paladin in cloth. Armor still counts through the 10% survival.
  - The page's checkbox "Healers: keep my best armor type" (shown for healers only, not saved) brings the old rule back.
  - Code: `rank.js` `freeArmor(S, keepArmor)` / `rankRows(..., keepArmor)`, mirrored in `gear_rank.py` (`keep_armor`). The addon, the stat weights and the weapon picks all use the default (free choice).
- **Stat weights** come from the Build Calculator's model for every spec, so the Gear Finder, calculator and DPS Charts share one model. Details: `references/stat-weights.md`.
- **One ranking.** `site/gear/rank.js` is the source of truth; the page and the addon use it.
  - `tools/gear_rank.py` is its only Python copy, used by the stat-weight sim, the weapon search and the item refresh.
  - After changing either, run `python tools/gear_rank_check.py` (needs Node). It compares both on every spec, level 10-60, faction and source setting (8,568 rankings) and must report 0 differ.
  - Its class and spec tables come from `tools/data/classes.json` through `tools/classes.py`. `rank.js` and the calculator keep inline copies, checked by `node tools/classes_check.mjs`.
- **Weapon speed** is the `speed` field of `data.json`'s items (the last field, weapons only; other rows end at `needs`). Fields are read by name (`tools/data/item_fields.json`). The page, `rank.js`, the Python tools and the addon generator read speed there, not from the tooltip text. Whatever builds or refreshes the items must fill it.
- **Weapon setups:**
  - Dual-wield specs (for example Fury Warrior) prioritize one-handers and wear the #1 and #2 picks together, with no off-hand item.
  - Specs using two-handers get no off-hand (left blank).
- **Unique-equipped rings and trinkets (owner's decision, 2026-12-09).** Rings and Trinkets wear #1 and #2 together, so #2 must be wearable with #1.
  - The groups are `data.json`'s top-level `unique` map (`{group: [item ids]}`), only from rings' and trinkets' "Unique-Equipped: <group> (1)" tooltip lines. `tools/item_refresh.py` `compare` lists a group that differs and `apply` writes it; never fill it by hand. Plain "Unique" items are not a group.
  - `rankRows` (mirrored in `gear_rank.py`): when the item scoring second shares #1's group, the best item outside that group moves up to #2; the rest keep score order. The stat-weight sim and the weapon search dress the character from those rows, so they follow.
  - The page notes a #3 from #1's group: "Can't be worn with #1 (Unique-Equipped: <group>)". The addon's lists follow `rank.js`.
- **Simulated weapons.** The #1 melee weapon for the 12 specs whose weapons swing is picked by simulation in the calculator's model (`data.json` `wsim`: the best 3 combinations per spec and level 10–60). Details: `references/weapon-picks.md`.

## After a change

- After any model change in `site/calc/py`: `python tools/regen.py` (every stage, starting with the gate that the Lua port equals the Python).
- After an item refresh, or a change to the weights or picks only: `python tools/regen.py --from weights`. It runs the weights and weapon-picks loop, the addon data, the charts and the gates.
- See `docs/regen.md` for both.
- Before touching the page or `rank.js`: `node tools/gear_snapshot.mjs > before.json`; a second run after the change must be identical unless a ranking change is intended.

## Known gaps

- Healers have no downranking in the model (half output stands in for it).
- The weapon search (`gear_weapons.py`) still gives the model no ranged weapon, as the original did.
