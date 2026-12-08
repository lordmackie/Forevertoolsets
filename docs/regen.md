# Regenerating outputs and the golden tests

Read this before running `tools/regen.py` or `tools/golden/`, or when one of them fails. Run from the repo, on Python 3.12.

## `tools/regen.py`: one command for every generated output

### Stages, in order

| Stage | What it does | Gate |
|---|---|---|
| `model` | Proves the Lua port equals the Python | `golden.py write` + `run_golden.lua`, and `gear_cap_check.py` |
| `weights` | `data.json`'s stat weights and weapon picks (the loop below) | — |
| `addon` | `gen_addon_data.mjs` | `addon_test.mjs` |
| `charts` | `run_charts.py --write` | — |

- `classes_check`, `item_fields_check` and `gear_rank_check` run first, as a gate. The first failing gate stops the run.
- `python tools/regen.py` runs all stages. `regen.py STAGE ...` or `--from STAGE` runs some. After `item_refresh.py apply`: `--from weights`.
- `--skip-lua` skips the Lua gates and leaves the stage unstamped.

### The weights stage

- It always starts from the committed weights and picks (`git show HEAD:site/gear/data.json`), with the working tree's items.
- Each round: `stat_weights.py --write`, then `gear_weapons.py --current <that start> --seen <earlier #1 picks>`, then `wsim_tools.py write`.
  - HEAD's #1 pick stays unless beaten by more than 0.5%.
  - HEAD's #1 pick, and every #1 pick of the run's earlier rounds, is always simulated.
- It repeats until the picks and the weights are both unchanged from the previous round.
- On a circle, or after 5 rounds, it runs one more `stat_weights.py` pass on the final picks, so the published weights describe the published picks. It prints what circled or did not settle, and does not fail for it.
- Two runs from the same inputs (model, items, committed `data.json`) give byte-identical `data.json` and `Data/*.lua`. A run from another starting `data.json` can land slightly elsewhere, which is why it always starts from HEAD's.
- The whole stage takes about 6 minutes.

### The stamp and `--check`

- The committed stamp `tools/data/regen_stamp.json` holds each stage's input and output hashes (line endings ignored). A stage updates its entry only after its gate passed.
- `regen.py --check` fails, naming the stage, when any input or output changed since. It also runs `golden.py check` against the committed golden baseline, so any change to the model's output fails it until fixed or promoted.
- `--check --deep` also reruns the addon and charts stages and compares.
- `regen.py stamp` accepts the current files without running.
- `golden.py promote`, `regen.py stamp` and `regen.py baseline` need the owner's tap: `.claude/settings.json` makes Claude ask before running them, and before editing the stamp, the golden baseline or that settings file.

### For a refactor

1. Before the edit: `regen.py baseline`. It snapshots the charts, the Gear Finder and one-round weights (one round from HEAD) into the git-ignored `tools/golden/ref/`. The golden outputs need no snapshot: their baseline is committed.
2. After the edit: `regen.py --refactor`. It runs the golden check against the committed baseline, and the charts, weights and Gear Finder must equal the snapshots.

A run without `--refactor` rewrites `tools/golden/ref/` from the current Python (the Lua gate's input). The committed golden baseline changes only through `golden.py promote`.

## Golden tests for the model

### What is committed

- The baseline is in `tools/golden/baseline/`:
  - `outputs.jsonl.gz`: every case's output, gzip -9 with header mtime 0.
  - `meta.json`: the sha256 of the payloads, and the case count.
- The payloads are not committed. They are rebuilt from tracked data and code only (`payloads.py`, `chart_builds.py`, the chart gear, `items.json`, `talents.json`, `classes.json`), never from the model.
- The reference also holds a `chart-row` case per DPS Charts spec: its chart build and gear through `engine.evaluate`, exactly as `tools/run_charts.py` calls it, raw values. So both checks guard the published charts.

### Commands

| Command | What it does |
|---|---|
| `python tools/golden/golden.py check` | Rebuilds the payloads, unpacks the baseline into the git-ignored `tools/golden/ref/`, runs `site/calc/py`. Must report 0 different for a refactor (bit-identical). Works in a fresh clone with nothing written first. |
| `python tools/golden/golden.py promote` | Runs the model and makes its outputs the new baseline. Python 3.12 only. |
| `python tools/golden/golden.py write` | Only records the current outputs into `ref/`. |
| `luajit tools/golden/run_golden.lua [Class ...]` | Checks the Lua port against `ref/`. After `check` that is the baseline; after `write` or `promote` it is the current Python. |

- If the payloads' fingerprint differs from `meta.json`, `check` stops with one message: "payload inputs changed since the baseline, so re-promote".
- Run `promote` on purpose, in the same commit as an intended model or data change, so the refresh shows in review as a changed `.gz`. Nothing runs it automatically.
- All three `golden.py` commands take `--src DIR` to run another copy of the model instead of `site/calc/py`, for example the version from before a change, to see what it moved. `check --src` still compares with the committed baseline. `promote --src` would make that copy's outputs the baseline.
- `run_golden.lua` loads the model files in the order of `ForeverToolset.toc`'s `Data\ModelData.lua` and `Model\*.lua` lines.

### Lua for the checks

- LuaJIT is Lua 5.1, like WoW. Mac: `brew install luajit`.
- Windows: Lua 5.1 from `choco install lua`, Node from `choco install nodejs-lts`, with `LUA` pointing at that `lua.exe`, and Python 3.12+.
- More in the `wow-forever-addon` skill's client reference.

## Other checks (no game needed)

- `node tools/addon_test.mjs`: the addon's lists equal the site's for every spec, level and faction; the FTS1 export decodes with the site's decoder.
- `node tools/classes_check.mjs`: class and spec tables in JS and Lua equal `tools/data/classes.json`.
- `node tools/item_fields_check.mjs`: item field names in JS equal `tools/data/item_fields.json`; every row has a valid length.
- `node tools/gear_snapshot.mjs > before.json` before touching the Gear Finder page, then diff a second run. The output must be identical.
