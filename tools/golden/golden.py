"""Golden tests for the Build Calculator model (site/calc/py).

  python3 tools/golden/golden.py write   [--src DIR]   record outputs to tools/golden/ref/  (do this BEFORE a refactor)
  python3 tools/golden/golden.py check   [--src DIR]   recompute and compare with the reference: must be identical

Each payload runs engine.calculate(payload, debug=True) in the calculator's mode ('elite'); the level-60 'fill'/'best'
payloads also run in the DPS Charts' mode ('chart'). The 'chart-row' cases are the published DPS Charts: every chart
spec's build and gear (tools/chart_builds.py, tools/data/chart_gear60.json) through engine.evaluate exactly as
tools/run_charts.py calls it (own rotation, chart mode, Survival may go ranged), raw values. Outputs are compared as
exact JSON strings (floats round-trip exactly), so "identical" means bit-identical. ref/payloads.jsonl is also the
input for the Lua port's runner.
"""
import argparse, importlib, json, os, shutil, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(ROOT, 'tools'))
import payloads as P
import chart_builds


def chart_rows():
    """The DPS Charts' cases: (spec key, evaluate arguments), one per chart spec."""
    gear = json.load(open(os.path.join(ROOT, 'tools', 'data', 'chart_gear60.json'), encoding='utf-8'))
    return [(k, dict(cls=cls.capitalize(), talents=tal, gear_profile=gear[k], spec=k, mode='chart', survival_ranged=True))
            for k, (cls, tal) in chart_builds.B.items()]


def load_model(src):
    tmp = tempfile.mkdtemp(prefix='fts-model-')
    for f in os.listdir(src):
        shutil.copy(os.path.join(src, f), os.path.join(tmp, f[:-4] if f.endswith('.py.txt') else f))
    sys.path.insert(0, tmp)
    for m in ('engine', 'model', 'heal', 'lp', 'ret60', 'tank60'):
        sys.modules.pop(m, None)
    engine = importlib.import_module('engine')
    return engine, sys.modules['model']


def run(src):
    engine, M = load_model(src)
    cases = P.build()
    out = []
    t0 = time.perf_counter()
    for pid, p in cases:
        out.append((pid, 'elite', p, engine.calculate(json.dumps(p), debug=True)))
    for pid, p in cases:
        if '/L60/fill/best' in pid:
            out.append((pid, 'chart', p, engine.calculate(json.dumps(p), debug=True, mode='chart')))
    for k, a in chart_rows():
        r = engine.evaluate(a['cls'], a['talents'], a['gear_profile'], spec=k, mode='chart', survival_ranged=True)
        out.append((k, 'chart-row', a, json.dumps(r, default=str)))
    print(f'{len(out)} runs in {time.perf_counter() - t0:.1f} s', file=sys.stderr)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['write', 'check'])
    ap.add_argument('--src', default=os.path.join(ROOT, 'site', 'calc', 'py'))
    ap.add_argument('--ref', default=os.path.join(HERE, 'ref'))
    a = ap.parse_args()
    res = run(a.src)
    if a.cmd == 'write':
        os.makedirs(a.ref, exist_ok=True)
        with open(os.path.join(a.ref, 'payloads.jsonl'), 'w') as fp, open(os.path.join(a.ref, 'outputs.jsonl'), 'w') as fo:
            for pid, mode, p, o in res:
                fp.write(json.dumps(dict(id=pid, mode=mode, payload=p)) + '\n')
                fo.write(json.dumps(dict(id=pid, mode=mode, out=o)) + '\n')
        print(f'wrote {len(res)} golden outputs to {a.ref}')
        return
    ref = [json.loads(l) for l in open(os.path.join(a.ref, 'outputs.jsonl'))]
    assert len(ref) == len(res), f'reference has {len(ref)} runs, now {len(res)}'
    bad = 0
    for r, (pid, mode, p, o) in zip(ref, res):
        assert (r['id'], r['mode']) == (pid, mode)
        if r['out'] != o:
            bad += 1
            if bad <= 5:
                x, y = json.loads(r['out']), json.loads(o)
                diffs = [k for k in sorted(set(x) | set(y)) if x.get(k) != y.get(k)]
                print(f'DIFF {mode} {pid}: keys {diffs}')
    print(f'{len(res) - bad} identical, {bad} different')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
