"""Gear Finder: weapons picked by simulation at every level 10-60, for the specs whose weapons swing.

For each spec and level: the Gear Finder's own picks (tools/gear_rank.py, the Python copy of rank.js) fill every other
slot; among its top-scoring weapons every legal main-hand/off-hand or two-hand combination is tried in the calculator's
level-aware model (ranks, talents and enemies of that level) and ranked by single-target damage (tanks: threat). The
best few combinations go into data.json as 'wsim' (tools/wsim_tools.py), so the page can show them first (by item
signature, so Alliance/Horde twins and filters still work).

usage: python tools/gear_weapons.py <out.json> [--data site/gear/data.json] [--model site/calc/py] [--chart]
  --chart  the DPS Charts' search instead: level 60 only, against the charts' level-63 boss (model MODE 'chart'),
           with the charts' rules (Paladin tanks use Seal of Fury).
Talents: each spec's 51-point chart build (tools/chart_builds.py), cut to the level's points in tree order.
The model is loaded through tools/calc_model.py (shared with the stat-weight simulation).
Ported on Nov 25, 2026 from the original gf_weapons.py; the search itself is unchanged.
"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gear_rank as GR
from chart_builds import B as BB

args = sys.argv[1:]
opt = lambda name, default: args[args.index(name) + 1] if name in args else default
OUT = os.path.abspath(args[0])
DATA = os.path.abspath(opt('--data', os.path.join(ROOT, 'site/gear/data.json')))
MODEL = os.path.abspath(opt('--model', os.path.join(ROOT, 'site/calc/py')))
CHART = '--chart' in args

import calc_model as CM
E, M, _ = CM.load(MODEL, chart=CHART)
D = GR.load(DATA)
truncate, items_from = CM.truncate, CM.items_from


def paladin_tank_threat():
    if not CHART: return M.paladin_tps('boss')[0]
    _K = M.K                                     # the charts' Paladin tanks use Seal of Fury (as tools/run_charts.py)
    M.K = lambda spell, cls=None: False if spell == 'Seal of Righteousness' else _K(spell, cls)
    try: return M.paladin_tps('boss')[0]
    finally: M.K = _K


TANK = {'protection-warrior': lambda: M.warrior('protection-warrior', 'boss', tps=True)[0],
        'protection-paladin': paladin_tank_threat,
        'feral-tank-druid': lambda: M.druid('feral-tank-druid', 'boss', tps=True)[0]}
DUAL, TWO = GR.DUAL_SPECS, GR.TWOHAND_SPECS
SPECS = sorted(DUAL | TWO | set(TANK) | {'survival-hunter'})


def score(key, L, g, tal):
    cls = BB[key][0].capitalize()
    CM.set_character(key, L, tal, E.gear_profile(items_from(g), L))
    return TANK[key]() if key in TANK else E.FN[cls](key, 'boss')[0]


sig = lambda it: None if it is None else [it[1], it[2], GR.speed_of(it), sorted(it[11].items())]
out, t0 = {}, time.time()
for key in SPECS:
    out[key] = {}
    for L in ([60] if CHART else range(10, 61)):
        tal = truncate(BB[key][0], BB[key][1], L - 9)
        c = GR.bis(D, key, L, want_candidates=True)
        cur_mh, cur_oh = c['cur']
        if key in DUAL: combos = [(m, o) for m in c['mh'][:8] for o in c['oh'][:8] if m[0] != o[0]]
        elif key in TWO: combos = [(w, None) for w in c['two'][:8]]
        elif key in TANK: combos = [(m, cur_oh) for m in c['mh'][:10]]
        else: combos = [(m, o) for m in c['mh'][:8] for o in c['oh'][:8] if m[0] != o[0]] + [(w, None) for w in c['two'][:8]]
        base = GR.bis(D, key, L)

        def swap(m, o):                                   # base gear with these weapons (stats swapped, no rescan)
            st = dict(base['stats'])
            for it, sgn in ((cur_mh, -1), (cur_oh, -1), (m, 1), (o, 1)):
                if not it: continue
                hand_oh = it in (cur_oh, o) and it is not cur_mh and it is not m
                for k_, v_ in it[11].items():
                    if k_ == 'weapon_dps' and hand_oh: continue
                    st[k_] = st.get(k_, 0) + sgn * v_
            g = dict(base, stats=st)
            g['mh'] = dict(dps=m[11].get('weapon_dps', 0), speed=GR.speed_of(m) or 2.6, twohand=m[1] == 'Two-Hand', type=m[2])
            g['oh'] = dict(dps=o[11].get('weapon_dps', 0), speed=GR.speed_of(o) or 2.6) if o and o[1] in ('One-Hand', 'Off Hand (Weapon)') else {}
            g['shield'] = bool(o and o[1] == 'Off Hand (Shield)')
            return g
        res = []
        for m, o in combos:
            try: v = score(key, L, swap(m, o), tal)
            except Exception: continue
            res.append((v, m, o))
        res.sort(key=lambda x: -x[0])
        seen, keep = set(), []
        for v, m, o in res:                                  # the best 5 distinct combinations
            k_ = json.dumps([sig(m), sig(o)])
            if k_ in seen: continue
            seen.add(k_); keep.append([round(v, 1), sig(m), sig(o)])
            if len(keep) == 5: break
        out[key][L] = keep
    print(f"{key:22s} done  {time.time() - t0:6.0f} s", flush=True)
json.dump(out, open(OUT, 'w'))
