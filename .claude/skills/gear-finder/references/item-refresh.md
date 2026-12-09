# Refreshing items after a patch

## Steps

1. `python tools/item_refresh.py fetch` downloads every item's live tooltip from `nether.wowhead.com/forever/tooltip/item/<id>` into `tools/.cache/` (git-ignored). `--force` refetches, and keeps a tooltip Wowhead replaced as `<id>.prev.json` (how a removed required level is seen, below).
2. `python tools/item_refresh.py compare` sorts every item (below). No files change.
3. `python tools/item_refresh.py apply --all`, or `apply --ids ...`. It updates name, item level, required level, class mask, quality, stats text, stats and speed in both `site/gear/data.json` and `site/calc/items.json`, and the "(est.)" flag for a removed level. It also writes the rings' and trinkets' unique-equipped groups into `data.json`'s `unique` map (every item's with `--all`, those items' with `--ids`). Nothing else moves.
4. `python tools/regen.py --from weights`: the `gear_rank_check` gate, the stat weights (the Hunter loop reads the items), the weapon picks, the addon data and the charts.
5. Check whether `tools/data/chart_gear60.json` uses a changed item.

## What `compare` reports

- **Exact.**
- **The same in another form:** older Wowhead items store "damage and healing up to N" as Spell Damage N + Healing N; weapon DPS rounding; % to 0.05.
- **Changed on Wowhead:** applied by `--all`.
- **Unique-equipped group differs:** a ring or trinket whose "Unique-Equipped: <group> (1)" line differs from `data.json`'s `unique` map. Written by `apply`.
- **To read by hand:** an Equip line with a stat the script can't read, such as zone-conditional Forever trinkets ("tripled in Forest and Grassland areas") and party auras, or a "Classes:" line naming a class the script doesn't know. Never applied without `--force`.
  - The original pipeline stored those zone-conditional trinkets at their boosted value. That has been kept for now.

## Limits

- Slots, sources, factions and professions aren't refreshed and stay as they are.
- Required levels: about 2,000 quest rewards keep a level from the original pipeline that their tooltip never shows, so a tooltip without one doesn't mean it was removed. A level counts as removed only when the replaced tooltip (`<id>.prev.json`) still had one, or the item is named with `--req-gone` (in `compare` and `apply`) because Blizzard's notes say so. A removed level becomes item level - 5 (at least 1), or 60 above item level 60, marked "(est.)". Quest rewards' start levels are ticket patch-items-dec-2026/04.
- New items aren't added. The original pipeline (from Wowhead's item lists, which block scripts) isn't in the repo. Its raw pull is `E:\Claude\Forever Tool Set\wowhead-forever-gear.json`.
- The Tier 1 copy in `E:\Claude\Forever Tool Set\t1-refresh-pending\` is out of date: Wowhead's Tier 1 stats differed from it on many pieces.
