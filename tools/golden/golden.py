"""Golden tests for the Build Calculator model (site/calc/py).

  python tools/golden/golden.py check    [--src DIR]   recompute and compare with the committed baseline: must be identical
  python tools/golden/golden.py promote  [--src DIR]   make the current outputs the committed baseline (on purpose only)
  python tools/golden/golden.py write    [--src DIR]   record the current outputs to tools/golden/ref/ (no comparison)

The committed baseline is tools/golden/baseline/: outputs.jsonl.gz (every case's output, gzip level 9, header mtime 0,
so promoting unchanged outputs gives an identical file) and meta.json (the sha256 of payloads.jsonl and the case count).
The payloads are not committed: they depend only on tracked data and code (payloads.py, chart_builds.py, the chart
gear), never on the model, so they are rebuilt. `check` rebuilds them, stops with one message if their fingerprint
differs from meta.json (the payload inputs changed: re-promote), unpacks the baseline into the git-ignored
tools/golden/ref/ (payloads.jsonl + outputs.jsonl, the files run_golden.lua reads), then runs the model and compares.
`promote` runs the model, writes ref/ like `write`, then packs that ref/outputs.jsonl into the baseline and rewrites
meta.json (it runs the model itself, so it can never pack a stale ref/). Run it on purpose, in the same commit as an
intended model or data change, on Python 3.12 (the site's Pyodide). Nothing runs it automatically.

Each payload runs engine.calculate(payload, debug=True) in the calculator's mode ('elite'); the level-60 'fill'/'best'
payloads also run in the DPS Charts' mode ('chart'). The 'chart-row' cases are the published DPS Charts: every chart
spec's build and gear (tools/chart_builds.py, tools/data/chart_gear60.json) through engine.evaluate exactly as
tools/run_charts.py calls it (own rotation, chart mode, Survival may go ranged), raw values. Outputs are compared as
exact JSON strings (floats round-trip exactly), so "identical" means bit-identical. Files are written with LF line
endings on every platform, and the fingerprint is taken over those bytes.
"""
import argparse, gzip, hashlib, io, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BASE = os.path.join(HERE, 'baseline')
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(ROOT, 'tools'))
import payloads as P
import chart_builds


def chart_rows():
    """The DPS Charts' cases: (spec key, evaluate arguments), one per chart spec."""
    gear = json.load(open(os.path.join(ROOT, 'tools', 'data', 'chart_gear60.json'), encoding='utf-8'))
    return [(k, dict(cls=cls.capitalize(), talents=tal, gear_profile=gear[k], spec=k, mode='chart', survival_ranged=True))
            for k, (cls, tal) in chart_builds.B.items()]


def cases():
    """Every golden case in file order, as (id, mode, payload). The payloads-only build: no model is loaded."""
    built = P.build()
    out = [(pid, 'elite', p) for pid, p in built]
    out += [(pid, 'chart', p) for pid, p in built if '/L60/fill/best' in pid]
    out += [(k, 'chart-row', a) for k, a in chart_rows()]
    return out


def payload_lines(cs):
    return ''.join(json.dumps(dict(id=pid, mode=mode, payload=p)) + '\n' for pid, mode, p in cs)


def fingerprint(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def run(src, cs):
    """The model's output for every case: [(id, mode, output JSON string)]."""
    import calc_model as CM       # tools/calc_model.py: the one loader of the model (fresh import from --src)
    engine, M, _ = CM.load(src)
    out = []
    t0 = time.perf_counter()
    for pid, mode, p in cs:
        if mode == 'chart-row':
            r = engine.evaluate(p['cls'], p['talents'], p['gear_profile'], spec=pid, mode='chart', survival_ranged=True)
            out.append((pid, mode, json.dumps(r, default=str)))
        elif mode == 'chart':
            out.append((pid, mode, engine.calculate(json.dumps(p), debug=True, mode='chart')))
        else:
            out.append((pid, mode, engine.calculate(json.dumps(p), debug=True)))
    print(f'{len(out)} runs in {time.perf_counter() - t0:.1f} s', file=sys.stderr)
    return out


def output_lines(res):
    return ''.join(json.dumps(dict(id=pid, mode=mode, out=o)) + '\n' for pid, mode, o in res)


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f: f.write(text)


def write(ref, payloads, res):
    put(os.path.join(ref, 'payloads.jsonl'), payloads)
    put(os.path.join(ref, 'outputs.jsonl'), output_lines(res))
    print(f'wrote {len(res)} golden outputs to {ref}')


def promote(ref, payloads, n):
    """Pack ref/outputs.jsonl (just written from the current model) into the committed baseline."""
    raw = open(os.path.join(ref, 'outputs.jsonl'), 'rb').read().replace(b'\r\n', b'\n')
    buf = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', compresslevel=9, fileobj=buf, mtime=0) as g: g.write(raw)
    gz = os.path.join(BASE, 'outputs.jsonl.gz')
    old = open(gz, 'rb').read() if os.path.exists(gz) else None
    os.makedirs(BASE, exist_ok=True)
    open(gz, 'wb').write(buf.getvalue())
    put(os.path.join(BASE, 'meta.json'), json.dumps(dict(payloads_sha256=fingerprint(payloads), cases=n), indent=1) + '\n')
    print(f'promoted {n} outputs to tools/golden/baseline/outputs.jsonl.gz ({len(buf.getvalue()):,} bytes, '
          + ('unchanged' if old == buf.getvalue() else 'changed') + ') and meta.json')


def unpack(ref, payloads, n):
    """Check the payload fingerprint against meta.json, then write the baseline into ref/. Exits on a mismatch."""
    meta_path, gz = os.path.join(BASE, 'meta.json'), os.path.join(BASE, 'outputs.jsonl.gz')
    if not (os.path.exists(meta_path) and os.path.exists(gz)):
        sys.exit('no committed golden baseline in tools/golden/baseline/; run `golden.py promote` on Python 3.12')
    meta = json.load(open(meta_path, encoding='utf-8'))
    if meta.get('payloads_sha256') != fingerprint(payloads) or meta.get('cases') != n:
        sys.exit('payload inputs changed since the baseline, so re-promote (python tools/golden/golden.py promote, '
                 'in the same commit as the change that moved them)')
    outputs = gzip.decompress(open(gz, 'rb').read()).decode('utf-8')
    put(os.path.join(ref, 'payloads.jsonl'), payloads)
    put(os.path.join(ref, 'outputs.jsonl'), outputs)
    return [json.loads(l) for l in outputs.splitlines()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['write', 'check', 'promote'])
    ap.add_argument('--src', default=os.path.join(ROOT, 'site', 'calc', 'py'))
    ap.add_argument('--ref', default=os.path.join(HERE, 'ref'))
    a = ap.parse_args()
    if a.cmd == 'promote' and sys.version_info[:2] != (3, 12):
        sys.exit(f"promote: this is Python {sys.version.split()[0]}; take baselines on 3.12 (the site's Pyodide): py -3.12")
    cs = cases()
    payloads = payload_lines(cs)
    if a.cmd == 'check':
        ref = unpack(a.ref, payloads, len(cs))                   # before the model run: a stale baseline stops here
    res = run(a.src, cs)
    if a.cmd in ('write', 'promote'):
        write(a.ref, payloads, res)
        if a.cmd == 'promote': promote(a.ref, payloads, len(res))
        return
    assert len(ref) == len(res), f'baseline has {len(ref)} runs, now {len(res)}'
    bad = 0
    for r, (pid, mode, o) in zip(ref, res):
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
