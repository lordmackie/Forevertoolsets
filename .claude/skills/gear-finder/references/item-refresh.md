# Refreshing items after a patch

## Steps

1. `python tools/item_refresh.py fetch` downloads every item's live tooltip from `nether.wowhead.com/forever/tooltip/item/<id>` into `tools/.cache/` (git-ignored). `--force` refetches.
2. `python tools/item_refresh.py compare` sorts every item (below). No files change.
3. `python tools/item_refresh.py apply --all`, or `apply --ids ...`. It updates item level, required level, quality, stats text, stats and speed in both `site/gear/data.json` and `site/calc/items.json`. Nothing else moves.
4. `python tools/regen.py --from weights`: the `gear_rank_check` gate, the stat weights (the Hunter loop reads the items), the weapon picks, the addon data and the charts.
5. Check whether `tools/data/chart_gear60.json` uses a changed item.

## What `compare` reports

- **Exact.**
- **The same in another form:** older Wowhead items store "damage and healing up to N" as Spell Damage N + Healing N; weapon DPS rounding; % to 0.05.
- **Changed on Wowhead:** applied by `--all`.
- **To read by hand:** an Equip line with a stat the script can't read, such as zone-conditional Forever trinkets ("tripled in Forest and Grassland areas") and party auras. Never applied without `--force`.
  - The original pipeline stored those zone-conditional trinkets at their boosted value. That has been kept for now.

## Limits

- It refreshes stats only. Names, slots, sources, factions, classes and professions aren't in the tooltip and stay as they are.
- New items aren't added. The original pipeline (from Wowhead's item lists, which block scripts) isn't in the repo. Its raw pull is `E:\Claude\Forever Tool Set\wowhead-forever-gear.json`.
- The Tier 1 copy in `E:\Claude\Forever Tool Set\t1-refresh-pending\` is out of date: Wowhead's Tier 1 stats differed from it on many pieces.
