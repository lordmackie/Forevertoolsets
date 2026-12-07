---
paths:
  - "tools/data/**"
  - "tools/items.py"
  - "tools/classes.py"
  - "tools/item_fields_check.mjs"
  - "tools/classes_check.mjs"
  - "site/gear/rank.js"
  - "tools/gear_rank.py"
  - "site/calc/index.html"
  - "addon/ForeverToolset/Ranking.lua"
---

# Item rows and class tables

## Item rows

- Items are compact arrays on disk, in two layouts: `site/gear/data.json`'s `items` (the *gear* layout) and `site/calc/items.json` (the *calc* layout).
- Both layouts are listed once, in `tools/data/item_fields.json`. Code reads rows by field name, never by number:
  - JS: `it[F.speed]` (`GearRank.F` in `rank.js`), `it[IF.stats]` and `it[IF.equip]` (`calc/index.html`).
  - Python (`tools/items.py`): `it[G.equip]`, `row[C.stats]`. It also has `speed_of`, `sig_of`, `gear_entry` (an item row as the model's gear input) and `copy_to_calc`.
  - The addon reads its own packed strings through `Ranking.Item`, already by name.
- The gear layout's `speed` is present only on weapons.
- To change a layout: change the JSON, then `F` / `IF` to match. `node tools/item_fields_check.mjs` must pass. It also checks every row has a valid length.
- The data files stay byte-identical under refactors.

## Class and spec tables

- One hand-written source: `tools/data/classes.json`. It holds:
  - what each class can wear and wield (`oneHand`, `twoHand`, ranged, relic, shield, dual wield, armor by level) and its class bit;
  - the calculator's roles per class;
  - the 28 specs, in DPS Charts order: class, chart label, **Gear Finder role**, dual-wield or two-hand.
- Python reads it through `tools/classes.py`: `gear_rank.py`, `golden/payloads.py`, `run_charts.py`'s chart rows, `gear_weapons.py`, and `stat_weights_sim.txt`'s roles.
- Three copies stay inline, because each tool folder is published on its own:
  - `site/gear/rank.js`;
  - `site/calc/index.html` (lower-case class names, including its `armorOK`);
  - `addon/ForeverToolset/Ranking.lua` (`CLASS_BIT`).
- `node tools/classes_check.mjs` checks those copies, and `data.json`'s spec `cls`/`role`, against the JSON.
- Change the JSON first, then the copies.
- The model's own data tables are not part of this. They live in `site/calc/py/tables.json`.
