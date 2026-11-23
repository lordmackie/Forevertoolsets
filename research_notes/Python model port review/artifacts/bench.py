"""Benchmark + instrumentation harness for the calculator model (read-only use of repo data)."""
import json, sys, time, statistics, os, cProfile, pstats, io
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pyport')
sys.path.insert(0, P)
SITE = '/Users/mark.marrano/projects/Forevertoolsets/site/calc'

# --- instrumented LP: count calls, sizes, pivots ---
import lp
src = open(os.path.join(P, 'lp.py')).read().replace('basis[row] = col', 'basis[row] = col; _IT[0] += 1')
ns = {'_IT': [0]}
exec(compile(src, 'lp_instr', 'exec'), ns)
LPLOG = []
def linprog_i(c, A_ub=None, b_ub=None, bounds=None, method=None):
    ns['_IT'][0] = 0
    t0 = time.perf_counter()
    r = ns['linprog'](c, A_ub, b_ub, bounds, method)
    dt = time.perf_counter() - t0
    nub = sum(1 for b in (bounds or []) if b[1] is not None)
    LPLOG.append(dict(n=len(c), rows=len(A_ub or []), ub=nub, m=len(A_ub or []) + nub, it=ns['_IT'][0], t=dt, ok=r.success))
    return r
lp.linprog = linprog_i
import engine, model as M, heal as H
H.linprog = linprog_i

TD = json.load(open(os.path.join(SITE, 'talents.json')))['classes']
ITEMS = json.load(open(os.path.join(SITE, 'items.json')))
BIT = dict(warrior=1, paladin=2, hunter=4, rogue=8, priest=16, shaman=32, mage=64, warlock=128, druid=256)
MELEE = {'warrior': {'one': ['Axe', 'Mace', 'Sword', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'two': ['Axe', 'Mace', 'Sword', 'Polearm', 'Staff']},
         'paladin': {'one': ['Axe', 'Mace', 'Sword', 'Miscellaneous'], 'two': ['Axe', 'Mace', 'Sword', 'Polearm']},
         'hunter': {'one': ['Axe', 'Sword', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'two': ['Axe', 'Sword', 'Polearm', 'Staff']},
         'rogue': {'one': ['Sword', 'Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'two': []},
         'priest': {'one': ['Mace', 'Dagger', 'Miscellaneous'], 'two': ['Staff']},
         'shaman': {'one': ['Axe', 'Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'two': ['Axe', 'Mace', 'Staff']},
         'mage': {'one': ['Sword', 'Dagger', 'Miscellaneous'], 'two': ['Staff']},
         'warlock': {'one': ['Sword', 'Dagger', 'Miscellaneous'], 'two': ['Staff']},
         'druid': {'one': ['Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'two': ['Mace', 'Staff']}}
RANGED = dict(warrior=['Bow', 'Gun', 'Crossbow', 'Thrown'], hunter=['Bow', 'Gun', 'Crossbow', 'Thrown'], rogue=['Bow', 'Gun', 'Crossbow', 'Thrown'],
              priest=['Wand'], mage=['Wand'], warlock=['Wand'])
RELIC = dict(paladin='Libram', shaman='Totem', druid='Idol')
SHIELD = {'warrior', 'paladin', 'shaman'}; DUAL = {'warrior', 'rogue', 'hunter'}

def armor_ok(c, ty, L):
    if not ty or ty in ('Cloth', 'Miscellaneous'): return True
    if ty == 'Leather': return c not in ('priest', 'mage', 'warlock')
    if ty == 'Mail': return c in ('warrior', 'paladin') or (c in ('hunter', 'shaman') and L >= 40)
    if ty == 'Plate': return c in ('warrior', 'paladin') and L >= 40
    return True

W = {'caster': dict(intellect=1, spirit=.4, stamina=.3, spell_power=1.3, spell_damage=1.3, fire_damage=.6, frost_damage=.6, shadow_damage=.6,
                    arcane_damage=.4, nature_damage=.4, holy_damage=.3, spell_healing=.5, crit=12, hit=12, mp5=2),
     'melee': dict(strength=1, agility=1.1, stamina=.3, attack_power=.5, crit=15, hit=15, weapon_dps=12, haste=10),
     'hunter': dict(agility=1.3, stamina=.3, attack_power=.5, ranged_attack_power=.5, crit=15, hit=15, intellect=.3, ranged_dps=12, weapon_dps=4),
     'tank': dict(stamina=1.5, armor=.08, defense=1.5, strength=.7, agility=.7, dodge=10, parry=10, block=.5, weapon_dps=8, hit=8),
     'healer': dict(intellect=1, spirit=.6, stamina=.3, spell_healing=1.2, spell_power=1.2, mp5=3, crit=8)}

def score(it, arch):
    return sum(W[arch].get(k, 0) * v for k, v in it[8].items())

def pick_gear(c, L, arch, two_hand=None):
    ok = [it for it in ITEMS if it[4] <= L and not (it[6] and not it[6] & BIT[c])]
    best = lambda cands: max(cands, key=lambda it: (score(it, arch), -it[0])) if cands else None
    gear = []
    def add(slot, it):
        if it: gear.append(dict(slot=slot, equip=it[2], type=it[3], stats=it[8], speed=it[9]))
    for sl in ['Head', 'Shoulder', 'Chest', 'Wrist', 'Hands', 'Waist', 'Legs', 'Feet']:
        add(sl, best([it for it in ok if it[2] == sl and armor_ok(c, it[3], L)]))
    for sl in ['Neck', 'Back']: add(sl, best([it for it in ok if it[2] == sl]))
    rings = sorted([it for it in ok if it[2] == 'Finger'], key=lambda it: (-score(it, arch), it[0]))[:2]
    for it in rings: add('Finger', it)
    tr = sorted([it for it in ok if it[2] == 'Trinket'], key=lambda it: (-score(it, arch), it[0]))[:2]
    for it in tr: add('Trinket', it)
    one = [it for it in ok if it[2] in ('Main Hand', 'One-Hand') and it[3] in MELEE[c]['one']]
    two = [it for it in ok if it[2] == 'Two-Hand' and it[3] in MELEE[c]['two']]
    if two_hand is True: mh = best(two) or best(one)
    elif two_hand is False: mh = best(one) or best(two)
    else: mh = best(one + two)
    add('Main Hand', mh)
    if mh and mh[2] != 'Two-Hand':
        if arch == 'tank' and c in SHIELD: add('Off Hand', best([it for it in ok if it[2] == 'Off Hand (Shield)']))
        elif c in DUAL and arch in ('melee', 'hunter'): add('Off Hand', best([it for it in one if it is not mh and it[2] == 'One-Hand'] + [it for it in ok if it[2] == 'Off Hand (Weapon)' and it[3] in MELEE[c]['one']]))
        elif arch in ('caster', 'healer'): add('Off Hand', best([it for it in ok if it[2] == 'Held In Off-hand']))
        elif c in SHIELD: add('Off Hand', best([it for it in ok if it[2] == 'Off Hand (Shield)']))
    if c in RELIC: add('Ranged', best([it for it in ok if it[2] == 'Relic' and it[3] == RELIC[c]]))
    elif c in RANGED: add('Ranged', best([it for it in ok if it[2] in ('Ranged', 'Thrown') and it[3] in RANGED[c]]))
    return gear

def talents_for(c, tree, points, second=None):
    """Fill `tree` top-down (row order, then column), respecting row gates and prerequisites, then `second`."""
    out = {}
    def fill(ti, budget):
        tr = TD[c][ti]; spent = 0
        for t in sorted(tr['talents'], key=lambda t: (t['r'], t['c'])):
            if budget <= 0: break
            if spent < 5 * t['r']: break
            if t['p'] and out.get(t['p'][0], 0) < t['p'][1]: continue
            k = min(t['m'], budget); out[t['n']] = k; spent += k; budget -= k
        return budget
    left = fill(tree, points)
    if left > 0 and second is not None: left = fill(second, left)
    if left > 0:
        for ti in range(3):
            if ti not in (tree, second) and left > 0: left = fill(ti, left)
    return out

# class, role, primary tree, secondary tree, gear archetype, two-hander?
CASES = [('Warrior', 'dps', 0, 1, 'melee', True), ('Warrior', 'dps', 1, 0, 'melee', False), ('Warrior', 'tank', 2, 0, 'tank', False),
         ('Paladin', 'dps', 2, 0, 'melee', True), ('Paladin', 'tank', 1, 0, 'tank', False), ('Paladin', 'heal', 0, 1, 'healer', False),
         ('Hunter', 'dps', 0, 1, 'hunter', True), ('Hunter', 'dps', 2, 1, 'hunter', True),
         ('Rogue', 'dps', 1, 0, 'melee', False), ('Rogue', 'dps', 0, 1, 'melee', False),
         ('Priest', 'dps', 2, 0, 'caster', None), ('Priest', 'heal', 1, 0, 'healer', None), ('Priest', 'heal', 0, 1, 'healer', None),
         ('Shaman', 'dps', 0, 2, 'caster', None), ('Shaman', 'dps', 1, 0, 'melee', True), ('Shaman', 'tank', 1, 0, 'tank', False), ('Shaman', 'heal', 2, 0, 'healer', None),
         ('Mage', 'dps', 0, 1, 'caster', None), ('Mage', 'dps', 1, 0, 'caster', None), ('Mage', 'dps', 2, 0, 'caster', None),
         ('Warlock', 'dps', 0, 1, 'caster', None), ('Warlock', 'dps', 1, 0, 'caster', None), ('Warlock', 'dps', 2, 0, 'caster', None),
         ('Druid', 'dps', 0, 2, 'caster', None), ('Druid', 'dps', 1, 2, 'melee', True), ('Druid', 'tank', 1, 2, 'tank', True), ('Druid', 'heal', 2, 0, 'healer', None)]

def payload(case, L):
    cls, role, tr, tr2, arch, two = case
    c = cls.lower()
    tal = talents_for(c, tr, L - 9, tr2)
    return dict(cls=cls, role=role, talents=tal, gear=pick_gear(c, L, arch, two))

if __name__ == '__main__':
    levels = [int(x) for x in (sys.argv[1].split(',') if len(sys.argv) > 1 else ['60', '40', '20', '10'])]
    reps = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    rows = []
    for L in levels:
        for case in CASES:
            p = payload(case, L)
            assert engine.level_for(sum(p['talents'].values())) == L, (case, L, sum(p['talents'].values()))
            js = json.dumps(p)
            del LPLOG[:]
            out = engine.calculate(js)
            lps = list(LPLOG)
            ts = []
            for _ in range(reps):
                t0 = time.perf_counter(); engine.calculate(js); ts.append(time.perf_counter() - t0)
            pr = cProfile.Profile(); pr.enable(); engine.calculate(js); pr.disable()
            st = pstats.Stats(pr); ncalls = st.total_calls
            rcalls = sum(v[1] for k, v in st.stats.items() if k[2] == 'R')
            o = json.loads(out)
            rows.append(dict(cls=case[0], role=case[1], tree=TD[case[0].lower()][case[2]]['name'], L=L, ms=statistics.median(ts) * 1000,
                             lp=len(lps), lp_ms=sum(x['t'] for x in lps) * 1000, lp_maxn=max([x['n'] for x in lps] or [0]),
                             lp_maxm=max([x['m'] for x in lps] or [0]), lp_it=sum(x['it'] for x in lps), lp_maxit=max([x['it'] for x in lps] or [0]),
                             lp_fail=sum(1 for x in lps if not x['ok']), calls=ncalls, R=rcalls,
                             st=(o.get('dps') or {}).get('st'), tps=(o.get('tps') or {}).get('st'), hps=(o.get('hps') or {}).get('hps')))
            r = rows[-1]
            print(f"{r['cls']:8s} {r['role']:4s} {r['tree']:13s} L{L:2d} {r['ms']:7.1f} ms  LP {r['lp']:3d} ({r['lp_ms']:5.1f} ms, n<={r['lp_maxn']:2d}, m<={r['lp_maxm']:2d}, piv {r['lp_it']:4d}, max {r['lp_maxit']:2d}, fail {r['lp_fail']})  calls {r['calls']:6d}  R {r['R']:5d}  st={r['st']} tps={r['tps']} hps={r['hps']}")
    json.dump(rows, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bench_rows.json'), 'w'), indent=1)
    ms = [r['ms'] for r in rows]
    print('median ms', statistics.median(ms), 'max', max(ms), 'total LP calls', sum(r['lp'] for r in rows))
