"""Gear Finder: weapons picked by simulation at every level 10-60, for the specs whose weapons swing.

For each spec and level: the Gear Finder's own picks (tools/gear_rank.py, the Python copy of rank.js) fill every other
slot; among its top-scoring weapons every legal main-hand/off-hand or two-hand combination is tried in the calculator's
level-aware model (ranks, talents and enemies of that level) and ranked by single-target damage (tanks: threat). The
best few combinations go into data.json as 'wsim' (tools/wsim_tools.py), so the page can show them first (by item
signature, so Alliance/Horde twins and filters still work).

usage: python tools/gear_weapons.py <out.json> [--data site/gear/data.json] [--model site/calc/py] [--chart]
                                     [--current data.json]
  --current  the data.json whose wsim row 1 is the current #1 pick (default: --data). The current pick stays #1
           unless a challenger beats it by more than 0.5% (MARGIN; tanks: threat), so near-ties don't flip the pick
           from run to run. It is always simulated while it is still an item, even outside the top 8/10 by score
           (owner's decision 11, model-fixes 04); if it is no longer an item, the best one wins.
           Only row 1 keeps the current pick; the other rows stay in damage order. Not with --chart.
  --seen FILE  earlier #1 picks to simulate too, even outside the top 8/10 ({spec: {level: [[main-hand signature,
           off-hand signature or null], ...]}}, as this script writes them). regen.py passes every #1 pick of the
           run's earlier rounds (owner's decision 12, model-fixes 04), so a weapon that won once stays a candidate.
           Those no longer an item are skipped. Only --current's pick is held by the margin.
  --chart  the DPS Charts' search instead: level 60 only, against the charts' level-63 boss (model MODE 'chart'),
           (Paladin tanks use Seal of Fury, as everywhere).
Talents: each spec's 51-point chart build (tools/chart_builds.py), cut to the level's points in tree order.
The model is loaded through tools/calc_model.py (shared with the stat-weight simulation).
Ported on Nov 25, 2026 from the original gf_weapons.py; the search itself is unchanged.
"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gear_rank as GR
import classes as CL
import items as IT
from items import G
from chart_builds import B as BB

args = sys.argv[1:]
opt = lambda name, default: args[args.index(name) + 1] if name in args else default
OUT = os.path.abspath(args[0])
DATA = os.path.abspath(opt('--data', os.path.join(ROOT, 'site/gear/data.json')))
MODEL = os.path.abspath(opt('--model', os.path.join(ROOT, 'site/calc/py')))
CHART = '--chart' in args
CURRENT = None if CHART else os.path.abspath(opt('--current', DATA))
MARGIN = 0.005                       # a challenger must beat the current #1 pick by more than this (0.5%)

import calc_model as CM
E, M, _ = CM.load(MODEL)
D = GR.load(DATA)
truncate, items_from = CM.truncate, CM.items_from
MODE = 'chart' if CHART else 'elite'
TANK = {'protection-warrior', 'protection-paladin', 'feral-tank-druid'}
DUAL, TWO = CL.DUAL_SPECS, CL.TWOHAND_SPECS
SPECS = sorted(DUAL | TWO | TANK | {'survival-hunter'})


def score(key, L, g, tal):
    """Single-target damage of the spec's own rotation (tanks: threat) with this gear, at level L (= 9 + talent points)."""
    r = E.evaluate(BB[key][0].capitalize(), tal, E.gear_profile(items_from(g), L), spec=key, mode=MODE,
                   results=('tps',) if key in TANK else ('st',))
    return r['tps']['st']['value'] if key in TANK else r['dps']['st']['value']


sig = lambda it: None if it is None else IT.sig_of(it)      # written as JSON: [equip, type, speed, [[stat, value], ...]]
pair = lambda m, o: json.dumps([sig(m), sig(o)])


def current_picks(path):
    """{(spec, level): the #1 combination in that data.json's wsim, as (main hand, off hand or None) rows of D's
    items (matched by signature, the lowest index), or None when one of them is no longer an item."""
    if not path: return {}
    C = json.load(open(path, encoding='utf-8'))
    first = {}
    for it in D['items']: first.setdefault(json.dumps(sig(it)), it)
    find = lambda i: None if i is None else first.get(json.dumps(sig(C['items'][i])), False)
    out = {}
    for k, lv in C['wsim'].items():
        for L, rows in lv.items():
            if not rows: continue
            m, o = find(rows[0][0]), find(rows[0][1])
            out[(k, int(L))] = None if m in (None, False) or o is False else (m, o)
    return out


def seen_picks(path):
    """{(spec, level): [(main hand, off hand or None), ...]}: the --seen picks that are still items, as rows of D."""
    if not path: return {}
    first = {}
    for it in D['items']: first.setdefault(json.dumps(sig(it)), it)
    find = lambda s: None if s is None else first.get(json.dumps(s), False)
    out = {}
    for k, lv in json.load(open(path, encoding='utf-8')).items():
        for L, prs in lv.items():
            got = [(find(m), find(o)) for m, o in prs]
            out[(k, int(L))] = [(m, o) for m, o in got if m not in (None, False) and o is not False]
    return out


CUR = current_picks(CURRENT)
SEEN = {} if CHART else seen_picks(opt('--seen', None))
out, t0 = {}, time.time()
for key in SPECS:
    out[key] = {}
    for L in ([60] if CHART else range(10, 61)):
        tal = truncate(BB[key][0], BB[key][1], L - 9)
        c = GR.bis(D, key, L, want_candidates=True)
        cur_mh, cur_oh = c['cur']
        if key in DUAL: combos = [(m, o) for m in c['mh'][:8] for o in c['oh'][:8] if m[G.name] != o[G.name]]
        elif key in TWO: combos = [(w, None) for w in c['two'][:8]]
        elif key in TANK: combos = [(m, cur_oh) for m in c['mh'][:10]]
        else: combos = [(m, o) for m in c['mh'][:8] for o in c['oh'][:8] if m[G.name] != o[G.name]] + [(w, None) for w in c['two'][:8]]
        cur = CUR.get((key, L))                           # the held #1 pick and the run's earlier #1 picks are always
        have = {pair(m, o) for m, o in combos}            # simulated, even outside the top 8/10
        for extra in ([cur] if cur else []) + SEEN.get((key, L), []):
            if pair(*extra) not in have: combos.append(extra); have.add(pair(*extra))
        base = GR.bis(D, key, L)

        def swap(m, o):                                   # base gear with these weapons (stats swapped, no rescan)
            st = dict(base['stats'])
            for it, sgn in ((cur_mh, -1), (cur_oh, -1), (m, 1), (o, 1)):
                if not it: continue
                hand_oh = it in (cur_oh, o) and it is not cur_mh and it is not m
                for k_, v_ in it[G.stats].items():
                    if k_ == 'weapon_dps' and hand_oh: continue
                    st[k_] = st.get(k_, 0) + sgn * v_
            g = dict(base, stats=st)
            g['mh'] = dict(dps=m[G.stats].get('weapon_dps', 0), speed=IT.speed_of(m) or 2.6, twohand=m[G.equip] == 'Two-Hand', type=m[G.type])
            g['oh'] = dict(dps=o[G.stats].get('weapon_dps', 0), speed=IT.speed_of(o) or 2.6) if o and o[G.equip] in ('One-Hand', 'Off Hand (Weapon)') else {}
            g['shield'] = bool(o and o[G.equip] == 'Off Hand (Shield)')
            return g
        res = []
        for m, o in combos:
            try: v = score(key, L, swap(m, o), tal)
            except Exception: continue
            res.append((v, m, o))
        res.sort(key=lambda x: -x[0])
        held = [x for x in res if cur and pair(x[1], x[2]) == pair(*cur)][:1]  # the current #1 pick, if it scored
        if held and res[0][0] <= held[0][0] * (1 + MARGIN):
            res = held + [x for x in res if x is not held[0]]                 # it stays #1; the rest in damage order
        seen, keep = set(), []
        for v, m, o in res:                                  # the best 5 distinct combinations
            k_ = pair(m, o)
            if k_ in seen: continue
            seen.add(k_); keep.append([round(v, 1), sig(m), sig(o)])
            if len(keep) == 5: break
        out[key][L] = keep
    print(f"{key:22s} done  {time.time() - t0:6.0f} s", flush=True)
json.dump(out, open(OUT, 'w'))
