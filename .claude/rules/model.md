---
paths:
  - "site/calc/py/**"
  - "addon/ForeverToolset/Model/**"
  - "tools/calc_model.py"
  - "tools/golden/**"
---

# The model (`site/calc/py`) and its Lua port

The model is shared by the Build Calculator, the DPS Charts, the Gear Finder's stat weights and weapon picks, and the addon. Terms: `GLOSSARY.md`. Regenerating and golden tests: `docs/regen.md`.

## Running it outside the browser

`tools/calc_model.py` copies the files `site/calc/py/manifest.json` lists to a temp folder (`*.py.txt` as `.py`) and imports them. Use it to check a model change before trying it in the browser:

```sh
python -c "import sys,json; sys.path.insert(0,'tools'); import calc_model as CM; E,_,_=CM.load(); print(E.calculate(json.dumps({'cls':'Mage','talents':{},'gear':[],'role':'dps'})))"
```

The payload is `{cls, talents: {talentName: rank}, gear: [{slot, equip, type, stats, speed}], role: 'dps'|'tank'|'healer'}`, the same JSON `calc/index.html` builds in `calculate()`.

## The one interface: `engine.evaluate`

`engine.evaluate(cls, talents, gear_profile, spec=None, role, mode, results, survival_ranged)` is the model's only interface.

- It alone sets the model's module state: level (9 + talent points, max 60), talents, builds, gear, fight mode, tank damage. Callers never touch `model` globals.
- Name a `spec` for *own rotation* (the DPS Charts, stat weights, weapon search). Name only a class for *best rotation*: every rotation in `SPECS[cls]`, best per result (the calculator).
- `results` picks single target, burst AoE, sustained AoE, threat, healing. Fewer is faster.
- `engine.calculate(payload)` is the calculator's thin adapter over it (payload in, JSON for the page out). It also names the rotations. `calculate(payload, debug=True)` adds every candidate rotation's raw totals, for the golden comparisons.

## Fight mode

- `evaluate(mode=...)`, stored as `model.MODE`: `'elite'` (calculator default: one elite of your level) or `'chart'` (DPS Charts: a level-63 raid boss).
- The DPS Charts also pass `survival_ranged=True`: Survival may use its ranged rotation where it does more. The Gear Finder's tools don't.
- Paladin tanks use Seal of Fury once learned, in both modes.
- The Gear Finder's stat weights and weapon picks run in `'elite'` mode, so a model change can move them.

## Character sheet

- `evaluate` also returns `sheet`: rows `(label, unbuffed, model)`. The model cell is `None` when equal, and `'—'` when that model doesn't read the row.
- The numbers come from each class's stats step, `model.stats(key, role)` -> `unbuffed` / `final`: `warrior_stats` ... `druid_stats` next to their class functions, `paladin_stats` over `ret60`/`tank60.char_stats`, `heal.stats` for healers.
- The class functions read their attack power, crit, hit and spell power from the same step, so `engine.sheet()` holds no formulas.
- With best rotation the model column follows the single-target rotation (DPS), the threat rotation (tank) or the healing rotation (healer).

## Modules

- `engine.py`: the entry point, above.
- `model.py`: all 28 specs. One function per class (`warrior`, `mage`, …, in `FN`) taking `(key, target)`, where target is `'boss'`, `'aoe'`, `'aoe_sus'`, `'elite1'` or `'elite1_sus'`, returning `(dps, breakdown)`. Mana and resource limits, downranking and talent-gated abilities live here.
- Spell ranks and level gating come from `ranks.json`, `learn.json`, `rankcast.json` (`R()`, `K()`).
- `lp.py`: rotations are allocated with a small LP, a scipy-free `linprog` replacement so it runs in Pyodide.
- `ret60.py`, `tank60.py`: detailed Paladin Retribution and Protection models, imported lazily by `model.py` for Paladins.
- `heal.py`: healer HPS and time-to-OOM.

## Data tables: `tables.json`

- The model's data tables live in `site/calc/py/tables.json`, one group per module:
  - `engine`: `SPECS`, `TANK`, `HEALER`.
  - `model`: `TALENT_SPELLS`, `BASE`, `AGI_CRIT`, `MELEE_BASE_CRIT`, `BASE_DODGE`, `RAGE_TAKEN_ARMOR`, `SPELL_CRIT`, `AMMO_DPS`, `COST`, `BASE_MANA`, `REGEN`.
- Each module reads its group with `json.load`. The groups are generated into the addon's `Data/ModelData.lua` (`ns.ModelData.engine` / `.model`), so the Lua port has no copy.
- Each value has one source there. `heal.py` uses model's `BASE_MANA`, `REGEN` and `SPELL_CRIT`, and the character sheet reads them too.
- `ret60.py` / `tank60.py` get the Paladin's base mana and crit constants from `model.paladin_consts()` through `apply_level`. They don't import `model`.
- The intellect and spirit talent multipliers are one helper, `model.talent_stat_mults`, used by `heal.stats()`.
- `_notes` keep the sources and formulas. Top-level keys starting with `_` are skipped.
- `heal.SPECS` and `TANK_FN` are code and stay in the modules.

## The file list: `manifest.json`

`site/calc/py/manifest.json` is the one list of the model's files. The page's `boot()` and `tools/calc_model.load` (every offline tool, `golden.py` included) both read it. `calc_model.load` raises if the folder and the manifest disagree.

## The Lua port (`addon/ForeverToolset/Model/*.lua`)

- A function-for-function port of `site/calc/py`: same names, same operand order, Python module globals as fields of `ns.Model`. **Any change to `site/calc/py` must be mirrored here.**
- `Model/Py.lua` reproduces the Python behaviour the model depends on: truthiness of 0, `dict.get` defaults, insertion-ordered dicts (`Py.od`/`Py.set`/`Py.items`), first-wins `max`, stable sorts, CPython's compensated `sum()`.
- All nine classes are ported (`M.FN[cls]`, one file per class), with threat for the four tank specs (`E.TANK_FN`) and healing for the five healer specs (`ns.Heal.SPECS`). `res.unported` remains only as a guard.
- The Python-to-Lua rules are in the `wow-forever-addon` skill (`references/lua-model-port.md`).
