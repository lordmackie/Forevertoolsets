"""Compare gf_weapons.py output with the wsim in a Gear Finder data.json, and convert it to data.json's form.

python wsim_tools.py compare <data.json> <wsim_run.json>        how many spec/levels have the same #1 pick (and same top 5)
python wsim_tools.py write   <data.json> <wsim_run.json> <out data.json>   replace data['wsim'] (only that key changes)

data.json's wsim: {spec: {level: [[main-hand item index, off-hand item index or null], ...]}} (best first). The page
matches each index back by signature [slot, type, speed, sorted stats], so any Alliance/Horde twin index works; the
lowest index with the signature is used.
"""
import json, re, sys
from collections import Counter


def speed_of(it):
    m = re.search(r'speed ([\d.]+)', it[6] or ''); return float(m.group(1)) if m else None


def norm(sig):            # comparable form of a signature (float/int alike)
    if sig is None: return None
    slot, typ, spd, stats = sig
    return (slot, typ, None if spd is None else float(spd), tuple((k, float(v)) for k, v in stats))


def sig_of(it):
    return norm([it[1], it[2], speed_of(it), sorted(it[11].items())])


def load(data_p, run_p):
    D = json.load(open(data_p, encoding='utf-8'))
    run = json.load(open(run_p, encoding='utf-8'))
    first = {}
    for i, it in enumerate(D['items']):
        first.setdefault(sig_of(it), i)
    return D, run, first


def cur_sigs(D, key, L):
    return [(sig_of(D['items'][m]), sig_of(D['items'][o]) if o is not None else None) for m, o in D['wsim'].get(key, {}).get(str(L), [])]


def run_sigs(run, key, L):
    return [(norm(m), norm(o)) for _, m, o in run.get(key, {}).get(str(L), [])]


cmd = sys.argv[1]
D, run, first = load(sys.argv[2], sys.argv[3])
if cmd == 'compare':
    tot = top1 = top5 = 0
    diff = Counter()
    for key in run:
        for L in run[key]:
            a, b = cur_sigs(D, key, L), run_sigs(run, key, L)
            tot += 1
            if a[:1] == b[:1]: top1 += 1
            else: diff[key] += 1
            if a == b: top5 += 1
    print(f'{tot} spec/levels: #1 pick same in {top1}, whole top 5 same in {top5}')
    for k, n in sorted(diff.items()): print(f'   {k:22s} #1 differs at {n} levels')
elif cmd == 'write':
    out = {}
    missing = 0
    for key in run:
        out[key] = {}
        for L, rows in run[key].items():
            keep = []
            for _, m, o in rows:
                im, io = first.get(norm(m)), (first.get(norm(o)) if o is not None else None)
                if im is None or (o is not None and io is None): missing += 1; continue
                keep.append([im, io])
            out[key][L] = keep[:3]                  # data.json keeps the best 3
    assert set(out) == set(D['wsim']), 'spec list differs'
    D['wsim'] = out
    json.dump(D, open(sys.argv[4], 'w', encoding='utf-8'), ensure_ascii=True, separators=(',', ':'))   # byte-identical to the original format
    print('written; unmatched combinations skipped:', missing)
