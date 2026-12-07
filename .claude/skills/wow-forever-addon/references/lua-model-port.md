# The Lua port of the Build Calculator model (and how to port a class)

Background review with call graph, hidden state, Python-feature counts and LP analysis: `research_notes/Python model port review/findings.md` (artifacts in `artifacts/`).

## Design
- **Mirror, don't redesign.** Each Lua function corresponds to a Python function with the same name, arguments and *operand order* (floating-point results depend on it). Python module globals are fields of `M = ns.Model` (`M.LV`, `M.FIGHT`, `M.SUSTAIN`, `M.TGT`, `M.B`, `M.G`, `M.CLS[1]`, `M.CUR_TAL[1]`, `M.MODE`, `M.RESHIFT[1]`, `M.TANK_DMG`). Python's `_with_fight` decorator is `M.with_fight(fn)`; class files register `M.<cls> = M.with_fight(fn)` and `M.FN.<Class>`, and recursive option calls go through `M.<cls>(...)` (the wrapped one), exactly like Python.
- Files: `Model/Py.lua` (Python semantics), `Model/Lp.lua` (`ns.linprog`, same simplex/Bland/tolerances, compensated sums), `Model/Core.lua` (model.py shared part: set_level, R/K, char, crit, Melee, spell_mult, COST/BASE_MANA/REGEN, cost_mult, mana_gem, mana_limit, mana_budget, spell_base, cost_r, lv_cost, mk, downranks, rot_mana, lp_alloc, show_gain, flags), `Model/Engine.lua` (engine.py), one file per class.
- Data comes from `Data/ModelData.lua` (`ns.ModelData.RANKS/LEARN/RANKCAST`, and `ns.ModelData.engine/model/heal` from `site/calc/py/tables.json`, which `Engine.lua`, `Core.lua` and `Heal.lua` assign as `X = D.<group>.X`; never copy a table into `Model/*.lua`; rows are 1-based: `r[1]` level, `r[2]` amount (`false` if null), `r[3]` cost, `r[4]` cast time in rankcast).
- `Calc.lua` builds the payload like the site's `calculate()` and caches the result; the DPS tab shows it. Every class, tank and healer is ported; `Engine.calculate` keeps `res.unported = "class" | "tank" | "heal"` only as a guard. The tank block runs for classes in `E.TANK_FN` (threat function per class: Paladin, Warrior, Druid, Shaman); the HPS block for healer keys in `ns.Heal.SPECS` (all five).

## Python → Lua rules (the bugs to avoid)
| Python | Lua | Why |
|---|---|---|
| `if x:` on numbers/strings | `if Py.truthy(x)` | 0 and "" are true in Lua |
| `T = tal.get`; `T('X')`, `T('X', 0)` | `local T = M.Tget(tal)` | missing talent → nil / default |
| `a if c else b` | `Py.iff(c, a, b)` or `if` (if a side errors when evaluated, use `if`) | `c and a or b` breaks when a is 0/false |
| `x or default` | explicit check | 0 is truthy in Lua |
| `bool(...)`, `(cond)` used as a number | `Py.b(...)` | True*x |
| `dict` that is iterated, sorted, popped, or a breakdown | `Py.od()`, `Py.set/get/pop/items` | insertion order drives sums, ties, rotation names |
| `max(xs, key=f)` | `Py.maxby` (first max wins) | ties |
| `sorted(...)` | `Py.sorted(list, less)` (stable) | table.sort is unstable |
| `sum(...)` of floats | `Py.sum(list)` | CPython ≥3.12 compensated summation |
| kwargs `mk(n, m, d, ct, cd=6)` | `M.mk(n, m, d, ct, { cd = 6 })` | |
| `dict(e, k=v)` | `Py.copy(e, { k = v })` | |
| `e.get('cost', COST.get(...))` | `e.cost ~= nil and e.cost or (...)` | cost may be 0 |
| `s.split(' (')[0]`, `.replace`, `in`, `startswith` | `Py.split0`, `Py.replace`, `Py.contains`, `Py.startswith` | Lua patterns treat `(` `.` specially |
| `None` in bounds / tuples | `false` | nil makes array holes |
| `f'... {k} ...'` with ints | `..` (LuaJIT/WoW print integers as `2`) | |
| `round(x, 1)` | `Py.round1` | |
| `try/except Exception: continue` | `pcall` around the candidate (Engine) | never fires in 5,373 golden runs |
| tuple returns `return v, br` | multiple returns | |
| `x, _ = spell_mult(...)` / `spell_mult(...)[0]` | first return value; wrap in `( )` to truncate inside expressions | |
Also: Python evaluates dict-literal dispatch (`{...}[mode]()` / `.get(cls)`) — turn into if/elseif; dead computations whose results are never used may be omitted with a comment (e.g. Fire Mage's 30-round fixed point).

## Recipe: add a class or role function
Every class, tank and healer is ported, so this is for a new function or a rewrite of one.
1. **Baseline green:** `python3 tools/golden/golden.py check` (0 different) and `luajit tools/golden/run_golden.lua` (0 failures). `check` unpacks the committed baseline into the git-ignored `tools/golden/ref/`, so nothing needs writing first (see `docs/regen.md`).
2. **Read** the class function in `site/calc/py/model.py.txt` (`grep -n "^def <class>"`) and every helper it calls that is not yet in `Model/Core.lua` (e.g. `hcost`, `Melee` usage, `lp_alloc`, `mana_limit`, `TANK_DMG`, `tank60`/`ret60`/`heal` for Paladin/healers).
3. **Write** `Model/<Class>.lua` line by line using the table above; end with `M.<cls> = M.with_fight(<cls>)` and `M.FN.<Class> = M.<cls>` (Paladin: `paladin_tps` is also wrapped, position 0 → wrap a `function(tname)`).
4. **Register** the file: add it to `ForeverToolset.toc` (after `Model\Core.lua`, before `Model\Engine.lua`). That is the only list: `tools/golden/run_golden.lua` loads the model files in the order of the `.toc`'s `Data\ModelData.lua` and `Model\*.lua` lines.
5. **Test:** `luajit -bl addon/ForeverToolset/Model/<Class>.lua >/dev/null` or `luac -p` (syntax), then `luajit tools/golden/run_golden.lua <Class>`. The runner compares, per payload, every candidate rotation's raw `st/ae/aes` and unrounded breakdowns (`debug.runs`, relative 1e-9), the headline rotation names and notes (exact), rounded details (±0.1) and the sheet (every row's label, Unbuffed and model cells). Fix until 0 failures. Prove the test bites by temporarily changing a constant and seeing failures.
6. **Tank / heal roles:** the tank block of `engine.calculate` and all of `heal.py` are ported. For a new tank class add its threat function to `E.TANK_FN` in `Model/Engine.lua` (the runner then checks its tank payloads: `debug.tank` raw, `res.tps`). For a new healer add its spell-list function(s) to `H.SPECS` in `Model/Heal.lua` (Python lists become Lua lists); the runner compares `debug.heal` raw, `res.hps` (oom_s, mana, spend, rounded detail/casts) whenever the role isn't `unported`.
7. **In game:** user `/reload`s (restart if the TOC changed), runs `/fts probe` on a character of that class (check talent names vs `Data/Talents.lua` like the Mage check), opens `/fts dps`, and compares with the website via the Build code tab.
8. Update `references/plan.md` status.

## Golden harness details
- `tools/golden/payloads.py`: 27 class/role cases × 15 levels (9–60) × talent presets (fill, second tree first, 2 seeded random legal, illegal spreads at 20/40/60) × gear presets (archetype best, none, random subset, 2H/1H flip). Deterministic.
- `golden.py write|check|promote [--src DIR]` (what each does: `docs/regen.md`): copies `*.py.txt` to a temp dir, runs `engine.calculate(json, debug=True)` in `elite` mode for all payloads and `chart` mode for the level-60 `fill/best` ones, plus one `chart-row` case per DPS Charts spec through `engine.evaluate`; compares exact JSON strings (bit-identical).
- `run_golden.lua [Class ...]`: same payloads through the Lua engine (`E.calculate(payload, mode)`; `chart-row` cases through `E.evaluate`). JSON is read with `tools/golden/json.lua` (test-only).
- Timing: Python ~13 s for all 5,401 on Windows; Lua 5.1 ~21 s for all 5,401 (about 4 ms a calculation).
- Expected non-zero results (all classes ported, 2026-11-24): worst relative difference ~2e-16 where the model calls `math.exp`
  (Hunter Deadly Aspects, Warrior Deep Wounds): Lua's and Python's C math libraries can differ in the last bit when they are
  different builds (Windows); on the Mac both use the system libm and it was 0. Far inside the 1e-9 tolerance.
- Sheet text uses `Py.f1` and `Py.round1` (Python's `.1f` and `round(x, 1)`: the exact binary value, ties to even). They
  don't use printf's `%.1f`, because Microsoft's old C runtime (choco Lua 5.1 and WoW on Windows) misrounds it, e.g. a
  level-9 bare-hands weapon's 1.4499… as `1.5`. Don't format sheet decimals with `string.format("%.1f")`.
