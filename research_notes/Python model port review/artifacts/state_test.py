import json, sys, os, subprocess, collections, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'pyport'))
import bench, engine, model as M
EXC = collections.Counter(); EXS = {}
for cls, f in list(engine.FN.items()):
    def w(key, t, _f=f, _c=cls, **k):
        try: return _f(key, t, **k)
        except Exception as e:
            sig = f'{_c} {key} {t} {type(e).__name__}: {e}'; EXC[sig.split(":")[0] + ': ' + str(e)[:60]] += 1
            raise
    engine.FN[cls] = w
pays = []
for L in (60, 45, 30, 20, 12, 10, 9):
    for case in bench.CASES:
        pays.append(bench.payload(case, L))
for cls in engine.SPECS:                     # naked characters, every role, a range of levels
    for role in engine.ROLES[cls]:
        for L in (9, 10, 11, 15, 20, 25, 30, 40, 50, 60):
            pays.append(dict(cls=cls, role=role, talents=bench.talents_for(cls.lower(), 0, L - 9, 1), gear=[]))
print('payloads', len(pays))
fwd = [engine.calculate(json.dumps(p)) for p in pays]
print('exceptions caught by engine (forward pass):', sum(EXC.values()))
for k, v in EXC.most_common(20): print('  ', v, k)
rev = [engine.calculate(json.dumps(p)) for p in reversed(pays)][::-1]
diff = [i for i in range(len(pays)) if fwd[i] != rev[i]]
print('order-dependent outputs:', len(diff))
again = [engine.calculate(json.dumps(p)) for p in pays]
print('repeat-run diffs:', sum(1 for a, b in zip(fwd, again) if a != b))
# fresh-process check on a sample
json.dump(pays, open(os.path.join(HERE, 'pays.json'), 'w'))
json.dump(fwd, open(os.path.join(HERE, 'fwd.json'), 'w'))
