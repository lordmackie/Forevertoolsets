---
paths:
  - "site/index.html"
  - "site/calc/index.html"
  - "site/gear/**"
  - "site/charts/**"
  - "tools/gear_*.py"
  - "tools/stat_weights.py"
  - "tools/wsim_tools.py"
  - "tools/item_refresh.py"
  - "tools/run_charts.py"
  - "tools/chart_builds.py"
---

# The site's pages

## Shell: `site/index.html`

- A tab strip that lazily creates one `<iframe>` per tool (`data-src`) and keeps it alive.
- The active tab is synced to `location.hash` (`#gear-finder`, `#build-calculator`, `#dps-charts`) and `localStorage['toolset-tab']`.

## Gear Finder: `site/gear/`

Design decisions and procedures are in the `gear-finder` skill. Layout facts:

- All logic is client-side JS in `index.html` over `data.json`. The ranking itself is `rank.js` (`GearRank.rankRows`), shared by the page and the addon's generator, so in-game ranks equal the site's.
- `data.json` keys: `ranks`, `specs` (per-level stat weights, plus `cap` and `capset` for hit and expertise), `items`, icon sprite info, and `wsim` (the simulated weapon picks).
- `wsim` stores item positions in `items`, so item order matters.
- `stat_weights_sim.txt` is the Python stat-weight simulation. It is linked from the page as reference code and is **not executed** by the site. Rerun it with `python tools/stat_weights.py [--write]`.
- Capped stats (hit and expertise) are implemented in `rank.js` (`capAt`/`roomAt`/`score`), `gear_rank.py`, and `Ranking.lua` (`R.Score`/`R.Room`, rooms generated into `Data/Specs.lua`). The cap is `engine.gear_cap(cls, talents, spec)`, mirrored in Lua and checked by `tools/gear_cap_check.py`.
- Python tooling:
  - `tools/gear_rank.py`: the only Python copy of `rank.js`. `python tools/gear_rank_check.py` must report 0 differ after changing either.
  - `tools/gear_weapons.py`: the simulated weapon picks (`wsim`).
  - `tools/wsim_tools.py`: compare and store them.
  - `tools/item_refresh.py`: refresh item stats in `data.json` and `site/calc/items.json` from Wowhead's live tooltips (`fetch`, `compare`, `apply`).

## Build Calculator page: `site/calc/index.html`

- Handles the talents and gear UI (`talents.json`, `items.json`, read by field name).
- Boots Pyodide from `pyo/`. The stdlib is shipped base64 in `python_stdlib.zip.b64.txt`, through a fetch override.
- Fetches `py/manifest.json`, then every file it lists in parallel, and writes them into the Pyodide FS at `/calc` (`*.py.txt` as `.py`, other files under their own name).
- Calls `engine.calculate(payload)`.
- A new Python module or data file must be added to `site/calc/py/manifest.json`.

## DPS Charts: `site/charts/`

- The numbers are **hard-coded arrays** (`D`, `HD`, `TD`) in `index.html`'s script.
- They are produced offline, in chart mode at level 60, by `python tools/run_charts.py`. The chart builds are in `tools/chart_builds.py`, the chart gear in `tools/data/chart_gear60.json`.
- After a model change that affects level-60 results, regenerate them with `python tools/regen.py charts` (or `run_charts.py --write`, which replaces the three array lines in place), and check the "How these numbers were made" section.
