import json, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pyport'))
import bench, lp
PROBS = []
orig = bench.ns['linprog']
def cap(c, A_ub=None, b_ub=None, bounds=None, method=None):
    r = orig(c, A_ub, b_ub, bounds, method)
    PROBS.append(dict(c=c, A=A_ub, b=b_ub, bounds=[[b[0], b[1]] for b in bounds], x=r.x, fun=r.fun, ok=r.success))
    return r
lp.linprog = cap; bench.H.linprog = cap
for case in bench.CASES:
    bench.engine.calculate(json.dumps(bench.payload(case, 60)))
print(len(PROBS))
json.dump(PROBS, open('lp_probs.json', 'w'))
# python timing of solving all problems
t0 = time.perf_counter()
for _ in range(20):
    for p in PROBS: orig(p['c'], p['A'], p['b'], [tuple(b) for b in p['bounds']])
print('py ms per pass over all problems', (time.perf_counter() - t0) / 20 * 1000)
