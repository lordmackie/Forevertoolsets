import json, sys, os, random, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'pyport'))
import bench, engine
EXC = collections.Counter()
for cls, f in list(engine.FN.items()):
    def w(key, t, _f=f, _c=cls, **k):
        try: return _f(key, t, **k)
        except Exception as e:
            EXC[f'{_c} {key} {t} {type(e).__name__}: {str(e)[:70]}'] += 1; raise
    engine.FN[cls] = w
rng = random.Random(1)
top = collections.Counter(); crash = collections.Counter(); nodps = 0
N = 3000
for i in range(N):
    cls = rng.choice(list(engine.SPECS)); c = cls.lower()
    role = rng.choice(engine.ROLES[cls])
    pts = rng.randint(0, 51)
    allt = [t for tr in bench.TD[c] for t in tr['talents']]
    tal = {}
    while sum(tal.values()) < pts:
        t = rng.choice(allt); tal[t['n']] = min(t['m'], tal.get(t['n'], 0) + 1)
        if sum(tal.values()) > pts: tal[t['n']] -= 1
    L = engine.level_for(sum(tal.values()))
    arch = rng.choice(list(bench.W)); two = rng.choice([True, False, None])
    gear = bench.pick_gear(c, L, arch, two) if rng.random() < 0.8 else []
    if gear and rng.random() < 0.3: gear = rng.sample(gear, rng.randint(0, len(gear)))
    try:
        o = json.loads(engine.calculate(json.dumps(dict(cls=cls, role=role, talents=tal, gear=gear))))
        if o.get('dps') is None: nodps += 1
    except Exception as e:
        crash[f'{cls} {role} {type(e).__name__}: {str(e)[:80]}'] += 1
print('fuzz payloads', N, 'uncaught crashes', sum(crash.values()), 'no-dps results', nodps)
for k, v in crash.most_common(10): print('  CRASH', v, k)
print('exceptions swallowed by engine try/except:', sum(EXC.values()))
for k, v in EXC.most_common(15): print('  ', v, k)
