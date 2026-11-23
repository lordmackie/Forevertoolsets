# Python model review: porting it to Lua 5.1 for an in-game addon

Scope: `site/calc/py/*.py.txt` (engine, model, ret60, tank60, heal, lp) and the data files `ranks.json`, `learn.json` and `rankcast.json`. This was a read-only review; no repository file was changed. Line numbers refer to the `.py.txt` files as committed at `2fd11e1`.

Measurements were taken under CPython 3.13.4 on this Mac. The browser runs Pyodide 0.26.4, which is Python 3.12. The harness scripts are copied into `artifacts/` next to this file (§9).

---

## 0. Headline numbers

| Item | Value |
|---|---|
| Live Python code (no blanks or comments) | engine 218, model 1,559, ret60 255, tank60 288, heal 236, lp 52, so **~2,600 lines**, of which **~260 are dead** (§6.1) |
| Biggest functions | `mage` 232 lines, `druid` 194, `warrior` 187, `rogue` 143, `shaman` 137, `hunter` 124, `tank60.tank` 115, `engine.calculate` 103 |
| Max locals / upvalues in one function | 109 locals (`mage`), 35 free variables (`rogue.solve1`). Lua 5.1 allows 200 and 60, so this is fine with headroom. |
| `engine.calculate` time, CPython | **median 0.9 ms, max 2.3 ms** over 108 runs (27 class/role/tree builds × levels 60/40/20/10, filled talents, gear picked from items.json) |
| LP calls per calculate | 0 (Rogue, Paladin dps/tank, Shaman tank) to **96** (dual-wield Warrior); median 9. Max size **24 variables × 11 rows**, max **19 pivots** per LP and 430 per calculate. |
| LP share of runtime | 24–28% |
| Lua port of `lp.py` (written for this review) | **Bit-identical `x` on all 350 level-60 LPs.** The objective differs by ≤2e-16 relative, because Python ≥3.12 `sum()` is compensated. **1.9× faster** than CPython (Lua 5.5 used as a stand-in; see §5). |
| Hidden-state leakage | None observed. 359 payloads gave identical outputs run forward, reversed and repeated. |
| Exceptions swallowed by `engine.py:173` | **0** in 359 structured payloads plus 3,000 fuzzed ones (random talents anywhere, random or partial gear, every role). No uncaught crashes either. |
| Feasibility in game | Estimated **1–5 ms per calculate** in WoW's Lua 5.1, 20–100× under any plausible watchdog. **A per-click calculation needs no frame splitting.** |

---

## 1. Structure: call graph and hidden state

### 1.1 Call graph from `engine.calculate` (engine.py:142–244)

```
calculate(payload)
├─ json.loads, keep talents with rank > 0, level_for = min(60, 9 + points)        engine:143-146
├─ M.set_level(level)            writes M.LV, M.RAGE_C, M.INC1, M.TGT (clear+refill); reads M.MODE   model:41-52
├─ M.CUR_TAL[0] = talents                                                          engine:148
├─ gear_profile(gear, level)     -> {stats, mh, oh, ranged, wand, shield}          engine:46-70
├─ sheet()                       writes M.B[key], M.G[key]; M.char() (writes M.CLS[0]); melee_crit/spell_crit/lin   engine:73-102
├─ DPS candidates = SPECS[cls] entries of kind 'dps' (tanks: none unless MODE=='chart')   engine:157
│   for key: M.B[key], M.G[key] = build                                             engine:169
│     try: fn(key,'boss'); aoe_runs(key) = fn(aoe), fn(aoe_sus) [+ fn(elite1), fn(elite1_sus) unless Paladin]
│     except Exception: continue                                                    engine:170-174 (never fires, see §3)
│   fn = M.<class>, wrapped by _with_fight (model:1784-1807): sets globals FIGHT (120/30) and SUSTAIN, strips '_sus', restores in finally
│     class fn (key, tname[, flags]) -> (dps, breakdown)
│       char(key) [CLS], R()/K() [CLS, CUR_TAL, LV, RANKS, LEARN, TALENT_SPELLS], Melee, spell_mult, armor_mult, up/cdfrac [FIGHT]
│       casters + hunter:  rot_mana -> mana_budget [FIGHT, SUSTAIN via pool_scale] -> mana_gem/K; downranks [RANKCAST]; lp.linprog
│       warrior, bear:     lp_alloc -> lp.linprog (warrior: fixed-point loop, 6 rounds with an off-hand, model:399-409)
│       enh shaman:        mana_limit (model:755)
│       self-recursion:    warrior(sunder=True) 420, rogue(_snd=False / expose=True) 558/566/569,
│                          mage(ab_stack=True) 1031, mage(ice_barrier=True) 1073/1094   (re-enter the *wrapped* function)
│       paladin():         imports ret60/tank60, sets their POOL_SCALE/DOT_CRIT/MODE, apply_level(LV,R,lin) rewrites their constants in place,
│                          ret60.dps (swaps ret60.TGT in try/finally) / tank60.tank                       model:1655-1703
├─ Druid Cat winner: M.RESHIFT[0]=True; re-run aoe_runs('balance-druid'); finally False   engine:187-196
├─ best per result: max(runs, key=st/ae/aes); rotation_name (K with explicit cls), clean   engine:177-202
├─ tank role: f = warrior(tps)/paladin_tps/druid(tps)/shaman(tps) over 5 scenarios;
│   the damage is read back from the side channel M.TANK_DMG[base scenario], else fn(key, tn)   engine:204-227
└─ heal role: H.stats(key) [A.char, A.CLS, mutates A.BASE], H.SPECS[key](s) -> spells, H.best_rotation (LP), H.oom   engine:230-243
```

The number of model evaluations per calculate is (DPS candidates × 5 scenarios) plus the self-recursion and the inner option loops. Examples: Rogue `solve` runs 5 Rupture uptimes × 21 Death Mark rates × up to 4 builders (model:512, 527, 553). Enhancement Shaman runs 9 totem combos × Fire Nova on/off (model:1382-1386). Fire Mage runs a 30-round fixed point (model:995). Cat runs 2 × 2 × 3 rounds (model:1573-1582).

### 1.2 Hidden mutable state (and port risk)

| State | Where set | Where read | Risk |
|---|---|---|---|
| `M.FIGHT`, `M.SUSTAIN` | `_with_fight` decorator model:1784-1807 (rebinds the module functions at 1802-1807) | `up` 136, `cdfrac` 131, `pool_scale` 29, `rot_mana` 841, `mana_*`, warrior 256/258/393, rogue 443/508, mage 994/1002, druid 1488/1516/1527, and heal's `A.up` | **High.** Self-recursion goes back through the wrapper with an already-stripped scenario name. `SUSTAIN` survives only because of `sus or SUSTAIN` (1795). It is easy to get wrong in Lua, which has no `finally`. |
| `M.CLS[0]` | side effect of `char()` 151; `paladin()` 1659; `paladin_tps` 1729; `heal.stats` 45 | `R()`/`K()`/`has_talent_spell` when `cls` is omitted (most of the ~330 calls) | **High.** An `R()` call made before `char()` silently uses the previous class. |
| `M.CUR_TAL[0]` *and* `M.B[key][1]` | engine:148 and 169 (the same talents in two places) | `has_talent_spell` 80 vs every model `tal = B[key][1]` | Medium. Two sources of truth. |
| `M.B`, `M.G` (per-key registries) | engine:76, 169, 206, 233 | `char` 150-152, `cost_mult` 735, `paladin` 1662, 1732 | Medium. Global build registry. |
| `M.LV`, `RAGE_C`, `INC1`, `TGT` | `set_level` 41-52 (global, `TGT.clear()`) | everywhere | Medium. Level context. |
| `M.MODE` + 7 feature flags (`DRUID_FF`, `WL_COE`, `ROGUE_EA_OPTION`, `WAR_SUNDER_OPTION`, `FIRE_MB_PROCS`, `FIRE_AB_OPTION`, `NOVA_SHATTER`) | model:38, 905-911 | set_level, engine:156, models | Low. Config constants. The addon always uses `'elite'`. |
| `M.RESHIFT[0]` | engine:191/195 | druid 1486 | Medium. A one-shot flag. |
| `M.TANK_DMG` | warrior 378, druid 1642, shaman 1448, paladin_tps 1746 | engine:212-214 | **High.** An output side channel that must be popped before each scenario (engine:212). |
| `M.LAST['mps']` | `caster_rotation` 218/228 | nothing | Dead. |
| `M.LEARN` mutated at import | model:70 (`Instant Poison` = 20) | R | Low. Move it into learn.json. |
| `ret60`/`tank60` module constants (`BASE`, `HOLY_STRIKE`, `SEALS`, `TARGETS`, `BASE_HP/MANA`, `JOTC*`, `KINGS`, `DEVOTION`, `HS_ON`/`J_ON`/`RF_ON`, `LEVEL`) | `apply_level` rewrites them in place from a `_ORIG` deepcopy (ret60:270-302, tank60:320-348); `POOL_SCALE`, `DOT_CRIT`, `MODE` are poked by model:1657-1660 | the whole Paladin model | **High.** A global rewrite on every call, plus `ret60.TGT` swapped in try/finally (ret60:98-104). |
| `heal`: `A.BASE.setdefault('Paladin', …)` | heal:38 | | Low. It is a no-op today because model.BASE already has Paladin. Remove it. |
| Entry dicts mutated in `rot_mana` | `e.setdefault('cost_lv', …)` model:836 | later `rot_mana` calls on the same lists (warlock `dots`/`heals` reused 1271-1279; shaman `ent` 1362-1364) | Low (the value is idempotent) but surprising. Copy it instead. |

**The current flow resets all of this correctly.** No order dependence was found (§0), so a Python refactor can be checked bit-for-bit against today's outputs.

### 1.3 Refactor to explicit inputs (do this in Python first, bit-identical)

1. **`ctx` object built once in `calculate`:** `{level, cls, tal, prof (gear), mode, flags, ranks (precomputed, §5.3), targets}`. Pass it as the first argument to `R(ctx, spell, mode, talent)`, `K`, `char`, `up`, `cdfrac`, `lin`, `armor_mult`, `rot_mana`, `mana_budget`, `lp_alloc` and every class function. This removes `CLS`, `CUR_TAL`, `B`, `G`, `LV`, `TGT`, `RAGE_C` and `INC1`.
2. **Scenario as a value:** `sc = scenario(ctx, tname)` returns `{t=TGT[base], n, fight, sustain, pool_scale}`. Delete `_with_fight`, the module rebinding (1802-1807) and the duplicated `FN` (1706 vs 1806). Recursive option calls pass `sc` through, with no wrapper re-entry.
3. **Return values, not side channels:** tank functions return `(threat, threat_br, dmg, dmg_br)`. This deletes `TANK_DMG`. `druid(…, reshift=True)` replaces `RESHIFT`.
4. **Paladin constants as a value:** `pal = paladin_consts(ctx)` replaces both `apply_level`s, `_ORIG`, `POOL_SCALE`, `DOT_CRIT`, `MODE`, `HS_ON` and the rest. `ret60.dps(stats, …, pal, target)` and `tank60.tank(…, pal)` read `pal.HOLY_STRIKE` and so on.
5. **Healers:** `heal.stats(ctx, key)`. `cap_cd` uses `ctx`'s 120 s, as does `A.up`, which today reads whatever `M.FIGHT` happens to be.

After this, every function is pure: same inputs give the same outputs. That is exactly what a Lua port and a golden harness need.

---

## 2. Data vs logic

### 2.1 Tables that can move to shared JSON today (as-is, bit-identical)

| Block | Location | Notes |
|---|---|---|
| Rank tables | `ranks.json` (57 KB, 9 classes, 488 spells), `learn.json` (25 KB), `rankcast.json` (2 KB) | Already shared. **274 rank rows have `null` amount.** A JSON→Lua conversion must not create holes (`{60, nil, 395}`): emit `false` or use objects `{lv=,amt=,cost=}`. |
| Talent-taught abilities | `TALENT_SPELLS` model:56-66 | |
| Base stats, crit constants | `BASE` 110-112, `AGI_CRIT` 113, `MELEE_BASE_CRIT` 114, `SPELL_CRIT` 115, `AMMO_DPS` 116 | Paladin base stats are duplicated in ret60:15, tank60:15 and heal:38. |
| Mana costs | `COST` 717-728, `HUNTER_COST` 578-579 | Some entries are expressions (`0.15 * 1213`, `4 * 470`). Store the exact `repr()` of the double, or keep the expression in code. |
| Mana/regen | `BASE_MANA` 729, `REGEN` 730; heal:18-20 (with Paladin); engine:82 (with Paladin); ret60/tank60 `BASE_MANA 1512` | **4 copies.** Make it one table. |
| Targets | model `set_level` 48-52; ret60 `TARGETS` 37-38; tank60 `TARGETS` 32-37 | 3 copies with deliberate differences (Ret has no parry; the tank has swing and level). Use one table with all fields. |
| Mana gems | model:750 | |
| Curse of the Elements by level | model:1237 | |
| Totem names and legal combos | model:1380-1383 | |
| Feature flags, `MODE` | model:905-911, 38 | |
| Paladin spell constants | ret60:21-35 (HOLY_STRIKE, JOC, SOC, SOR, JOR, JOTC_BONUS, EXORCISM, CONSEC, HOW, JUDGE_MANA, JOTC_MANA, BOM); tank60:17-30, 103 (KINGS, DEVOTION, HOLY_STRIKE, HOLY_SHIELD, CONSEC, SEALS, JOTC) | HOLY_STRIKE, CONSEC, SoR/JoR (= `SEALS['righteousness']`) and JOTC are duplicated between the two files. |
| Spec registry and labels | engine `SPECS` 10-33, `TANK` 36, `HEALER` 37, `SKIP` 109 | These are user-visible strings. Share them so rotation names match exactly. |
| Talent names | site `talents.json` (`classes[cls][tree].talents[].n`) | 337 distinct talent names are referenced by the models. |

### 2.2 Inline spell numbers (could move later, as a "spell table")

AST counts: model.py has 2,661 numeric literals, of which 1,039 are non-trivial (302 distinct values). It has **144 `value * R('Spell')` base values**, **73 `coef * sp/ap` coefficients**, and 125 distinct spells looked up via `R`/`K`. heal.py has 55 base values and 31 coefficients, ret60 103 non-trivial literals, tank60 121. A `spells.json` (`{mage: {Fireball: {base: 495, coef: 1.0, cost: 410, ct: 3.5}}}`) would let both implementations read the same numbers.

Talent modifiers (`0.02 * T('Shadow Mastery')`) are tangled with the logic. Leave them inline; the golden tests will catch any drift.

### 2.3 Logic left after extraction (Lua line estimates, ~1.3× the Python length)

| Unit | Python code lines | Lua estimate | Notes |
|---|---|---|---|
| Shared core: R/K/char/Melee/spell_mult/up/cdfrac/armor_mult, rot_mana, mana_budget, mana_limit, downranks, mk/lv_cost/cost_r/spell_base/show_gain | ~210 | ~280 | `rot_mana` (41) and `mana_budget` (30) are the heart of every caster. |
| LP (`lp.py`) | 52 | **~80 (done, §4)** | |
| Engine (gear_profile, sheet, calculate, rotation_name, clean) | 218 | ~300 | |
| Warrior | 166 | ~215 | |
| Rogue | 128 | ~165 | No LP. |
| Hunter | 114 (+3) | ~150 | |
| Mage | 210 | ~270 | |
| Priest | 49 | ~65 | Smallest. |
| Warlock | 84 | ~110 | |
| Shaman (ele, enh, tank) | 124 | ~160 | |
| Druid (caster, cat, bear) | 179 | ~230 | |
| Paladin: paladin(), paladin_tps + live ret60 (~165) + live tank60 (~200) | ~435 | ~450 after unifying constants | |
| Healers (heal.py live) | ~210 | ~270 | |
| **Total** | **~2,350** | **~2,950 Lua** + generated data | |

---

## 3. Python features that don't translate directly to Lua 5.1

The counts come from an AST pass over engine, model, ret60, tank60, heal and lp. The pitfalls are ordered by risk.

| # | Construct | Count | Simplest Lua rewrite |
|---|---|---|---|
| 1 | **Truthiness of numbers and containers.** In Lua, `0`, `0.0`, `""` and `{}` are all *true*. | `if T('X')`: 75 (63 in model). Numeric names tested in `if`: ~22 (`flurry`, `da`, `bf`, `coe`, `gs_rate`, `rup`, `gar_rate`, `hs_extra`, `dm`, `lm_u`, `pom`, `fire_dps`, `ff_red`, `shock`, `cg`, `dk`, `scorch`, `swings`, `wand`…). Containers: `if parts`, `if not out`, `if not opts`, `if not rows`, `if not known`, `if runs`, `if best_` | Make `T(name)` always return a number (0 when missing) and write `T(x) > 0`. Write numeric tests as `~= 0`. Write container tests as `next(t) ~= nil` / `#t > 0`. **This is the biggest correctness risk. Lint for it.** |
| 2 | **`x or default` with 0/None semantics** | ~10 sites: engine:54 `float(speed or 0) or 2.0`, engine:62/64 `ranged_dps or dps`, engine:136 `sum(...) or 1`, lp:17 `b[0] or 0.0`, R 97 `r[1] or 0`, model:982 `mult or fire_mult`, engine:106/127/132 `(br or {})` | Write an explicit `if v == nil or v == 0 then`. |
| 3 | **Booleans in arithmetic** (`* (R(x) > 0)`, `* bool(T(..))`, `* K(..)`, `* has_r`, `* use_nova`, `* snd_on`, `* FIRE_MB_PROCS`) | 77 detected (46 in model, 26 in heal) and more via bool variables | Helper `b2n(c)` returns `c and 1 or 0`. Have `K()` and `pos(x)` return 0/1 numbers. |
| 4 | Keyword-arg calls / `**kwargs` | 317 / 21 (`mk(..., cd=6, cost_lv=...)` 195×, `spell(...)` in heal, `dict(e, dmg=...)`, `dict(share, **{...})`) | Pass a table literal, `mk{name=…, mode=…, dmg=…, ct=…, cd=6}`, and use helpers `copy_with(t, over)` and `merge(a, b)`. |
| 5 | Conditional expressions `a if c else b` | 257 | `c and a or b` is wrong when `a` can be 0/false/nil, **and 0 is common here**. Use a helper `iff(c, a, b)` (note: both sides are evaluated) or an `if` statement. |
| 6 | Tuple unpacking (assign / for) | 134 / 37 (e.g. `for nm, dmg, _, cost, rate in abil` model:358) | Function returns: Lua multiple returns. Stored tuples: arrays, `local nm, dmg, cost, rate = a[1], a[2], a[4], a[5]`, or named fields. |
| 7 | Comprehensions / generator expressions | 43 list, 27 dict, 23 generator (14 list comprehensions in lp) | Explicit loops. |
| 8 | `dict(...)` constructors / `.get` / `.items()` / `.values()` / `.update` | 120 / 137 / 39 / 29 / 24 | Tables. **`pairs()` order is arbitrary** (see 13). |
| 9 | Lambdas / nested defs | 40 / 13 nested (`mix`, `solve`, `solve1`, `fire_hit`, `nova_shatter`, `pk`, `lm_entry`, `variant`, `aoe_runs`, `add`) | `local function`. All are within the 60-upvalue limit (max 35). Replace mode dispatch through a dict of lambdas (`{'dot': lambda: ..}[mode]()`, model:224, 840) with `if/elseif`. |
| 10 | Exceptions for control flow | `try/except Exception: continue` engine:170-174; try/finally engine:192-195, ret60:101-104, model:1796-1797 | The except **never fires** (0 of 3,359 payloads), so drop it, or keep a `pcall` as a crash guard that logs. After §1.3 the finally blocks become plain code. Infeasible rotations already use sentinels (`rot_mana` returns `-1.0, {}` at 865; `rogue` returns `-1.0` at 557). |
| 11 | `max/min/sorted(key=)` | 7 / 6 (engine:137, 177, 197; model:97, 885-888, 975) | Loops with strict `>` (Python keeps the *first* maximum). `table.sort` is **not stable**: add the original index as a tie-break (engine:137 rotation ordering; model:888 sorts rank rows by level, and Fireball and Shadow Bolt have two level-60 rows, which changes the "rank N" labels). |
| 12 | `sum()` over floats | 42 | Python ≥3.12 `sum()` uses **Neumaier-compensated summation**; a naive Lua loop differs by ~1 ulp. Either port CPython's ~8-line algorithm as `ksum()` (to match bits), or accept a 1e-12 relative tolerance. |
| 13 | Dict insertion order relied on | breakdown sums, `rotation_name` ties, `best_rotation` `max(cnt.values())`, `show_gain` | Keep an ordered key list next to each breakdown (`br.keys = {…}`), or sort keys when it matters. |
| 14 | String ops | `.split(' (')`, `.replace(' cycle','')` (engine:134), `spell_base` 898-902, `startswith`, `endswith('_sus')`, `capitalize` 8× | Use `string.find(s, ' (', 1, true)` (**plain find**: `(` is a magic character in Lua patterns). `capitalize` also lower-cases the rest: `s:sub(1,1):upper()..s:sub(2):lower()`. |
| 15 | Float formatting | `'%.1f%%'`, `'%g%%'`, `'%.1f DPS, %.1f s'` engine:96-101; f-strings 26 (`{taps:.0f}`, `{f*100:.0f}%`, `{coe:.0%}`, `rank {i + 1}`, `{k} stack`) | `string.format` gives the same C printf output. `{coe:.0%}` becomes `string.format('%.0f%%', coe*100)`. Integer interpolation is fine in 5.1 (`2.0` prints `2`); in 5.3+ it prints `2.0`, so the **standalone runner must be 5.1**. |
| 16 | `round(x, 1)` | engine:102, 106, 243 | `tonumber(string.format('%.1f', x))`. Both round the exact binary value. Compare unrounded values in tests. |
| 17 | `isinstance(v, (int, float))` | 13 (breakdowns mix numbers with strings: `totems`, `mana`, `seal`, `note`) | `type(v) == 'number'`. Better: keep breakdowns numeric-only (§6.1). |
| 18 | `**`, `math.exp`, `math.ceil` | 4 / several | `^`, `math.exp`, `math.ceil`. libm can differ by an ulp between WASM musl, macOS and MSVC, which is covered by the tolerance. |
| 19 | Sets, `in`, slices, `next()`, `enumerate`, `zip`, `range` | 9 / 45 / 7 / 1 / 6 / 9 / 21 | Lookup tables `{[k]=true}`, numeric `for` loops (watch 0- vs 1-based `range`). |
| 20 | Identity `is` | model:889 `r is top` | Table identity `==` works the same. |
| 21 | Module import / `open()` / `json` | model:32, 69, 874; lazy `import ret60, tank60` model:1656 | WoW has no `io` and no `require`. Load data as generated `Data.lua` files listed in the TOC, through the addon namespace (`local _, ns = ...`). |

---

## 4. The LP solver

**`lp.py`** (59 lines) is a dense-tableau simplex with Bland's rule. It maximises `-c·x` subject to `A x ≤ b` and `lo ≤ x ≤ hi`. Lower bounds are shifted out and upper bounds are added as rows. It has a 500-pivot cap, which is never approached (max 19). If any `b < -1e-9` after the lower-bound shift, it returns `lo` with `success=False`.

| Caller | Rows (besides upper-bound rows) | Vars | Calls per model run | Notes |
|---|---|---|---|---|
| `lp_alloc` model:119 (Warrior dps and tps, Bear) | 2: resource (Rage), GCD | ≤ 8 | 1; **6** for a dual-wield Warrior (fixed point on the queued-swing share `q`, 399-409) | `success=False` maps to all zeros (128). Optional `lo` (Rend kept up first, 406). |
| `rot_mana` model:825 (all casters, Hunter ranged and melee, Ele Shaman, Balance/caster Druid) | 2–4: time, mana, shared-cooldown groups (Arcane Fire Blast, 856-860), Warlock health budget (866) | ≤ 24 (Mage: 8 Arcane cycles + fillers + downranks) | 1 per call, 1–3 calls per model run | Ignores `res.success`. It pre-checks that the lower bounds are feasible itself (863-865). |
| `heal.best_rotation` heal:190 | 1: cast time | ≤ 13 | 1–2 per calculate | |

Per calculate there are 0–96 LP calls (median 9), ≤430 pivots and 0–1.4 ms in CPython.

**Would a closed form or greedy give identical results?** Tested on all 350 level-60 problems:
- 1-row problems (the healers): greedy by value per second of cast time is **exact** (0/9 mismatches). This is the fractional knapsack, so heal could drop the LP.
- 2-row problems: greedy by row-0 ratio or by scarcest resource gets **78–89 of 269 wrong, by up to 77%** of the objective.
- 3-or-more-row problems: **54–65 of 72 wrong.**

So keep the simplex. It is small, deterministic and already ported.

**Port difficulty: low.** An 80-line Lua 5.1-syntax port (`artifacts/lp.lua`) reproduces every `x` bit-for-bit, and the objective within 2e-16 (the only difference is the compensated `sum()`). Keep the tolerances (1e-12, 1e-9) and Bland's first-index rule exactly. With inputs that differ by an ulp, a degenerate tie could pivot differently and give the same objective with a different split (§7.4).

---

## 5. Performance

### 5.1 CPython timings (`bench.py`, median of 5 runs, filled tree builds, gear picked from items.json per archetype)

| Level | Median ms | Max ms | Median / max LP calls | LP share |
|---|---|---|---|---|
| 60 | 1.27 | 2.25 (Destruction Warlock) | 9 / 96 (Fury) | 24% |
| 40 | 1.11 | 1.87 | 9 / 96 | 24% |
| 20 | 0.78 | 2.26 (Fury) | 9 / 96 | 28% |
| 10 | 0.59 | 1.96 (Fury) | 10 / 96 | 27% |

Per class at level 60: Rogue 0.5–0.7 ms (0 LPs), Paladin 0.4–0.5 (0–1), Priest 0.8–1.0 (10–13), Hunter 0.8 (15), Mage 1.4–1.8 (15–20), Druid 0.3–1.6 (5–9), Shaman 1.7–2.1 (0–9), Warlock 2.1–2.2 (21), Warrior 0.3–1.9 (5–96). Function calls per calculate: 1.7k–20k. `R()` calls: 70 (Bear) to 1,240 (Shaman).

### 5.2 Lua estimate

- On the same 350 LPs, Lua 5.5 took 3.7 ms per pass and CPython 7.0 ms, so Lua was 1.9× faster. Only Lua 5.5 was available, and building 5.1.5 from source was not permitted in that session. Lua 5.1 is typically 1.2–1.5× slower than 5.4/5.5 on table-heavy code, so expect **Lua 5.1 ≈ CPython speed or slightly faster**.
- In game that gives **~1 ms median and ≤5 ms worst case per calculate**, allowing generous overhead for table allocation and GC. There is no published watchdog value ("Insecure scripts exceeded execution limit", see `../WoW Forever addon development/data_and_packaging.md`), but historic reports are in the 100+ ms range, so the headroom is 20–100×.
- **Verdict: per-click (or per `PLAYER_EQUIPMENT_CHANGED`, debounced ~0.2 s with `C_Timer.After`) calculation is feasible synchronously.** No coroutine or frame splitting is needed. Run it out of combat as a matter of good practice.
- `heal.oom` (212-241) steps 0.5 s up to 1,800 s, at most 3,600 iterations once per calculate. Cheap, but a closed form is possible.

### 5.3 Cheap speedups, for both languages

- **Memoise `R()` per (class, spell, mode, talent) per calculate.** It does a list comprehension and two `max(key=lambda)` calls on every call, and is ~40% of Shaman's runtime (62k calls / 50 runs, cumtime 0.110 of 0.249 s). In Lua, build a per-level rank cache once in `ctx`.
- Memory: the generated data is ~100 KB of Lua (ranks + learn + rankcast + talent names). Items are *not* needed in game if stats come from the client (§7.3).

---

## 6. Simplification and clarity

### 6.1 Safe refactors (outputs stay bit-identical; verify with the golden set)

1. **Delete dead code (~260 lines):**
   - `caster_rotation` and `LAST` (model:212-230, 716), never called.
   - `run`, `run_tps`, `TANKS`, `__main__` (model:1710-1776, chart generation only; move them to an offline script).
   - The shadowed first `FN` (1706-1707).
   - ret60's gear optimiser and talent options (184-259) and `FINAL` (187).
   - tank60's `load_items`/`total_stats`/`score`/`optimise`/`PROT_CORE`/`OPTIONS`/`NO_WEAPON` (224-309).
   - `heal.run` and `__main__` (249-275).
   - Unused `casts` (heal:199), `add(..., targets=1)` (tank60:157), and `import random, re, sys, copy` once the optimisers are gone.
   - **`mana_limit`'s Mage/Druid/Warlock branches (767-779):** its only caller is Enhancement Shaman (1425).
2. **Remove no-op arithmetic:**
   - `+ 120 * 0` (595), `* 1.0` (600), the `… if False else …` dead branch (982).
   - `+ 0.0035 * 100 * … * 0` (1076), `+ 0.02 * T('Agonizing Flames', 0) * 0` (1286), `swings * M.land_w * 0 +` (1613).
   - `+ (0 if n == 1 else 0)` (1426), `if n > 1: tot -= 0` (1433).

   (`x + 0.0` and `x * 1.0` are exact for finite x.)
3. **Explicit context and scenario** (§1.3), and delete `_with_fight`.
4. **One Paladin constants module:** merge ret60/tank60 BASE, BASE_HP/MANA, HOLY_STRIKE, CONSEC, SoR=`SEALS.righteousness`, JUDGE/JOTC mana, JOTC, and the two ~30-line `apply_level`s.
5. **Shared helpers for repeated formulas:**
   - In `mage`: Flamestrike ×3 (1035/1091/1167), Arcane Explosion ×3 (1036/1079/1164), Frostbolt ×3, Arcane Missiles ×3, Fire Blast ×3, Frost Nova ×2.
   - Deep Wounds ×2 (348/415).
   - The mana pool/regen/frac block in `mana_limit` vs `mana_budget` (758-763 vs 794-800).
   - Wand damage ×2 (786/818).
   - The level-scaled base-stat formula ×3 (model:158, ret60:282, tank60:331).
   - The Paladin crit formula ×4 (engine:89-90, ret60:80-81, tank60:75-76, heal:48).
   - The seal/Crusader loops in `paladin` vs `paladin_tps` (1673-1677 vs 1740-1746).

   Keep the operand order so the floating-point results stay identical.
6. **Split functions over 150 lines by spec and scenario**, mirroring `SPECS` keys:
   - `mage` → fire_st / fire_aoe / frost_st / frost_aoe / arcane_st / arcane_aoe.
   - `druid` → caster / cat / bear.
   - `warrior` → setup + dps + tps.
   - `shaman` → ele / enh (the enh tps tail).
   - `hunter` → ranged_st / ranged_aoe / melee / pet.
   - `engine.calculate` → dps_runs / tank_runs / heal_runs.

   That gives 1:1 Lua files and easier diffs.
7. Keep breakdown values numeric only. Move `totems`, `mana`, `seal` and `note` to separate fields. `clean()` already drops them, so the calculator output is unchanged.
8. Replace the `{…}[mode]()` lambda dispatch with if/elif. Copy entries in `rot_mana` instead of `setdefault`. Fold model:70 into learn.json.
9. Memoise `R()` (§5.3).

### 6.2 Changes that would alter numbers (owner decisions; do them only with regenerated goldens and, at level 60, regenerated DPS Charts arrays)

- **heal.priest absorb uses unscaled base values:** `da * (664 + 0.286 * H)` (heal:122, 130) and `(413 + 0.429 * H)` (heal:133) ignore `Ra(…)`, while the heal itself is rank-scaled. Below max rank this over-counts Divine Aegis.
- **`mana_budget` melee fallback uses `TGT['boss']` armor** whatever the scenario (model:821). In calculator mode boss = elite, so nothing changes today, but chart AoE is affected.
- **Inconsistent Rage from Bloodrage:** `R('Bloodrage','avail')` (304) vs `K('Bloodrage')` (382). Equivalent today; make them one call.
- **`R(…, 'cost')` used as the damage scale** for Rain of Fire (1308), Searing/Magma/Flametongue/Windfury/Grace of Air/Strength of Earth/Mana Spring totems, and Seal of Righteousness and Fury (ret60:286-287, tank60:335). Intentional where the amount is missing (274 null amounts), but document it.
- **The engine's level comes only from talent points** (`9 + points`, engine:42). A live character with unspent points, or an addon that reads the real level, will disagree with the site. Consider an optional `level` in the payload (a format change the site would ignore unless implemented).
- `up()` says "180 s fight" in its docstring but uses `FIGHT` (136). Fix the docstring (no number change).
- Replacing compensated `sum()` with naive loops changes ulps only. Acceptable, but regenerate the goldens.

---

## 7. Cross-comparison and test strategy

### 7.1 Golden-vector generator (Python, e.g. `tools/golden/gen_golden.py`, outside `site/`)

- **Payload grid**, deterministic and seeded:
  - Every `(class, role)` in `engine.ROLES`.
  - Levels {9, 10, 11, 12, 15, 20, 25, 30, 35, 40, 45, 50, 55, 58, 60}. Level follows from talent points, so generate `L - 9` points.
  - Talent presets: none; each tree filled top-down with row gates and prerequisites (`talents_for` in `bench.py`); 31/20 splits; 3 seeded random *legal* builds; plus a fuzz set of illegal talent spreads, since the engine doesn't enforce trees.
  - Gear presets: none; archetype pick per level from items.json (caster, melee, hunter, tank, healer; 2H vs 1H+OH; shield; wand vs bow); random subsets; edge cases (no main hand, off-hand only, Hunter without ranged, Rogue without off-hand).
  - About 28 class/roles × 15 levels × ~8 talent sets × ~4 gear sets ≈ **13k payloads in ~15 s**.
- **Record** `engine.calculate` output plus a debug block. Add `calculate(payload, debug=True)`, which returns every candidate run (`runs` with st/ae/aes per key), the per-scenario raw totals and breakdowns before `clean()`/rounding, and `char()` stats per key. Store JSONL plus a generated `golden.lua` (Lua literals; `null` → `false`; floats via `repr()` for exact round-trip).
- Run it in both `MODE='elite'` (calculator) and `MODE='chart'` at level 60. The chart run also guards the hard-coded DPS Charts arrays.

### 7.2 Lua 5.1 runner (outside the game)

- Use a standalone **`lua5.1`**, not 5.3+, because of integer/float `tostring` and `%d` differences and the missing `//` and `bit32`. QuestieDB tests Forever the same way. In CI: `apt-get install lua5.1` on ubuntu.
- `run_golden.lua golden.lua` loads the addon's model files with a namespace shim (`local ns = {}; loadfile(f)('FTS', ns)`). For each payload it calls `ns.calculate(payload)` and compares:
  - Scalars: |a-b| ≤ 1e-9·max(1,|b|).
  - Rotation names and sheet strings: exact.
  - Breakdowns: same key set, values within tolerance, order ignored.
  - Debug candidates: each `(key, scenario)` total within tolerance. This localises a failure to one class function and scenario.
- It exits non-zero and prints the first failing payload id with a reproducible JSON payload, so the Python side can rerun it directly.
- Unit level: compare the outputs of `R()`, `char()`, `Melee`, `spell_mult` and `rot_mana` on recorded inputs, and the 350 recorded LPs (`lp_probs.json` / `lp_probs.lua`, already bit-identical with `lp.lua`).

### 7.3 In-game export (FTS1 build code)

- Site format (index.html:426, 433-442): `'FTS1.' + base64url(JSON {c, r, t, g})`, with `+`→`-`, `/`→`_` and the `=` padding stripped. Fields:
  - `c`: lower-case class.
  - `r`: `'dps' | 'tank' | 'heal'`.
  - `t`: `{talentName: rank}`.
  - `g`: `{siteSlot: itemId}`, with slots `Head, Neck, Shoulder, Back, Chest, Wrist, Hands, Waist, Legs, Feet, Finger 1, Finger 2, Trinket 1, Trinket 2, Main Hand, Off Hand, Ranged`.

  `loadcode` checks only `c`, `r` and that `t`/`g` are objects. **Extra fields are ignored**, so the addon can append `x = {v=addonVersion, lvl=UnitLevel, res={st, aoe, aoe_sus, tps, hps}, stats={…}}` for a side-by-side check without breaking the site.
- Addon side:
  - Inventory slots 1,2,3,15,5,9,10,6,7,8,11,12,13,14,16,17,18 map to the slots above.
  - Talents come from the classic tab API (`GetTalentInfo`) or `C_Traits`. Which works on Forever is unverified (`examples_and_templates.md`). Names must match `talents.json` `n`, so validate them against the shipped list and report unknown names.
  - JSON-encode with a 30-line encoder, or `C_EncodingUtil.SerializeJSON`/`EncodeBase64` if the 12.x-based client exposes them (unverified; keep a pure-Lua base64 fallback). Lua strings are already UTF-8 bytes, matching `btoa(unescape(encodeURIComponent()))`.
  - Show the code in a selectable EditBox, because addons can't write to the clipboard.
- Site side: the site calculates from `items.json` stats for the same item IDs. That checks the *model port*; comparing `x.stats` with the sheet checks the addon's *stat extraction*. Items missing from items.json are silently dropped by `calculate()` (index.html:405), so the addon should warn about them. Enchants, random suffixes and set bonuses are not represented.
- An optional later site change: if a pasted code has `x`, show "addon vs site" deltas.

### 7.4 Nondeterminism and other things that break golden tests

- `random` is imported in ret60:12 but **never used**. Remove it. No other randomness, time or I/O affects the results.
- **Near-ties amplify ulp noise into discrete flips.** Examples: `max(runs)` (engine:177/197), `if v2 > v` option checks (420-423, 567, 1032, 1074), filler choices (985, 1081, 1254, 1496, 1543), Bane choice (1254), totem combos (1447/1451) and LP degeneracy. The runner should classify a mismatch as a "tie flip" when the Python debug block shows the runner-up within 1e-9 relative. Python can also export the decision margins.
- Breakdown values after an LP can differ with the objective unchanged (degenerate optima). Compare totals tightly and breakdowns loosely, or only when no tie is flagged.
- Python `sum()` is compensated; libm `exp`/`pow` can differ by an ulp across Pyodide, macOS and Windows. Use a 1e-9 relative tolerance.
- Lua `pairs()` order and the unstable `table.sort` must not leak into outputs (§3 #11, #13).
- `round()` in the outputs: compare raw values from the debug block.

---

## 8. Recommendation and order of work

**Port a subset first. Port everything eventually:** the cost per class is moderate and runtime is a non-issue. Build the shared caster pipeline once (`rot_mana` + `mana_budget` + `downranks` + LP), since 6 of 9 classes use it, and leave Paladin (its own ~360-line sub-model and the most global state) and healers for last.

| Step | Work | Why here |
|---|---|---|
| 0 | **Addon MVP: FTS1 export only** (`/fts` → code in an EditBox, plus the `x` debug block). | Value on day one, and the cross-check tool for every later step. |
| 1 | **Python, bit-identical:** golden generator plus debug mode, then the §6.1 deletions and §1.3 context refactor. Re-verify against the goldens after each step. | Removes the hidden state before it is duplicated. |
| 2 | Shared data → JSON plus a generator for `Data.lua` (null-safe rows, exact doubles). | Only logic gets duplicated. |
| 3 | Lua core: R/K (memoised), char, Melee, spell_mult, armor_mult, up/cdfrac, LP (done), engine skeleton (gear_profile, sheet, candidate loop, rotation_name, clean), `run_golden.lua` on lua5.1. | |
| 4 | **Priest** (49 lines) | Smallest class; exercises `rot_mana`, `mana_budget`, downranks (Smite) and a talent-taught ability. |
| 5 | **Warlock** (84), then **Mage** (210) | Same pipeline; adds health budgets, group caps, cycles and option recursion. |
| 6 | **Rogue** (128) | No LP. Energy model and option recursion. |
| 7 | **Hunter** (114) | `rot_mana` with fixed cast times, melee path and pet. |
| 8 | **Warrior** (166) | `lp_alloc`, the fixed-point loop and the tank threat path. |
| 9 | **Druid** (179) | Three sub-models plus the `reshift` path. |
| 10 | **Shaman** (124) | Totem combos, `mana_limit`, tank path. |
| 11 | **Paladin** (after unifying ret60/tank60 constants) | The most global state. |
| 12 | **Healers** (heal.py) | A 1-row LP, which could become greedy (proven exact on all recorded cases), and `oom`. |

The cheapest useful milestone is steps 0–5, which deliver all pure-caster DPS in game with golden parity.

---

## 9. Artifacts from this review

Copied from the session scratchpad into `artifacts/` next to this file:

- `bench.py`: payload builder (legal top-down talents, gear picked from items.json), timing, LP instrumentation (calls, sizes, pivots).
- `state_test.py`: order-dependence and exception check over 359 payloads.
- `fuzz.py`: 3,000 random payloads.
- `ast_count.py`: construct counts for §3.
- `dump_lp.py`, `lp_probs.json`, `to_lua.py`, `lp_probs.lua`, `lp.lua`: the recorded LPs, the Lua LP port and the bit-identity and timing check.

The Lua 5.1 speed is an estimate: only Lua 5.5 was installed when this was measured.

---

## Summary: top recommendations

1. **In-game calculation is cheap.** ~1–2 ms in CPython and an estimated ≤5 ms in WoW Lua 5.1, so compute synchronously per click with no frame splitting.
2. **Refactor the hidden state out in Python first,** keeping outputs bit-identical: `FIGHT`/`SUSTAIN` via the `_with_fight` decorator, `CLS`, `CUR_TAL`, `B`/`G`, `TANK_DMG`, `RESHIFT`, and ret60/tank60's in-place `apply_level`. Use an explicit `ctx`/scenario. Today's outputs are order-independent, so this can be verified exactly.
3. **Keep the simplex.** Greedy is exact only for the healers' 1-row LP and wrong for up to 77% of the objective elsewhere. The 80-line Lua port already reproduces every LP solution bit-for-bit.
4. **Build the golden harness before porting:** about 13k seeded payloads with a debug block of per-candidate results, a lua5.1 runner with a 1e-9 relative tolerance and tie-flip detection, and FTS1 export with an extra `x` block for live checks.
5. **Watch the Lua pitfalls.** Numeric and container truthiness (~100 sites) and `a if c else b` / `x or default` with zeros are the main correctness risks. Unstable `table.sort`, `pairs()` order and compensated `sum()` are the main sources of ulp drift.
6. **Delete ~260 dead lines** and merge duplicate constants (4× base mana, 3× targets, 2× Paladin spell tables) into shared JSON. Fix the Divine Aegis base-value inconsistency only as a deliberate number change.
7. **Order of work:** FTS1 export MVP, then the Python refactor and goldens, shared data, the Lua core, Priest, Warlock, Mage, Rogue, Hunter, Warrior, Druid, Shaman, Paladin, and healers last.
