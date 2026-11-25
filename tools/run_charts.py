"""Regenerate the DPS Charts arrays (D, HD, TD) from the model, the chart builds and the chart gear.

usage: python tools/run_charts.py [model src dir, default site/calc/py] [--gear FILE]
  Builds: tools/chart_builds.py (checked against tools/data/talents9.json). Gear: tools/data/chart_gear60.json, the
  Gear Finder's level-60 best in slot with Combat Rogue's main hand changed to Grand Marshal's Right Hand Blade
  (Nov 23, 2026, after a chart-mode weapon search: tools/gear_weapons.py --chart). Survival Hunters use their ranged
  rotation in single target when it does more (owner's decision of Nov 23, 2026).
Prints JSON {D: [...], HD: [...], TD: [...]} with the same rows and order as site/charts/index.html.
"""
import json, os, re, shutil, sys, tempfile, importlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
args = sys.argv[1:]
GEAR = os.path.abspath(args[args.index('--gear') + 1]) if '--gear' in args else os.path.join(HERE, 'data', 'chart_gear60.json')
pos = [a for i, a in enumerate(args) if not a.startswith('-') and a != 'survival-ranged-st' and (i == 0 or args[i - 1] != '--gear')]
src = os.path.abspath(pos[0] if pos else os.path.join(ROOT, 'site', 'calc', 'py'))
SURVIVAL_RANGED_ST = True   # owner's decision of Nov 23, 2026

# the model: copy *.py.txt out as .py into a temp dir and import it
tmp = tempfile.mkdtemp(prefix='fts-charts-')
for f in os.listdir(src):
    shutil.copy(os.path.join(src, f), os.path.join(tmp, f[:-4] if f.endswith('.py.txt') else f))
sys.path.insert(0, tmp)
sys.path.insert(1, HERE)
os.chdir(tmp)
M = importlib.import_module('model')
H = importlib.import_module('heal')

import chart_builds
B = chart_builds.B
bad = {k: chart_builds.check(k)[0] for k in B if chart_builds.check(k)[0]}
if bad: print('ILLEGAL BUILDS', bad, file=sys.stderr)
G = json.load(open(GEAR, encoding='utf-8'))

M.MODE = 'chart'
M.set_level(60)
for k, (cls, tal) in B.items():
    M.B[k] = (cls, tal); M.G[k] = G[k]
def tal_of(k):
    M.CUR_TAL[0] = B[k][1]          # talent-taught spells are known only with their talent (model.has_talent_spell)


_stats = H.stats
H.stats = lambda key: (tal_of(key), _stats(key))[1]


def best(fn, k, *names):
    out = None
    for n in names:
        tal_of(k)
        v, br = fn(k, n)
        if out is None or v > out[0]: out = (v, br)
    return out


NAMES = [('arms-warrior', 'Arms Warrior'), ('fury-warrior', 'Fury Warrior'), ('protection-warrior', 'Protection Warrior'),
         ('combat-rogue', 'Combat Rogue'), ('assassination-rogue', 'Assassination Rogue'), ('subtlety-rogue', 'Subtlety Rogue'),
         ('beast-mastery-hunter', 'Beast Mastery Hunter'), ('marksmanship-hunter', 'Marksmanship Hunter'), ('survival-hunter', 'Survival Hunter'),
         ('fire-mage', 'Fire Mage'), ('frost-mage', 'Frost Mage'), ('arcane-mage', 'Arcane Mage'),
         ('shadow-priest', 'Shadow Priest'), ('holy-priest', 'Holy Priest'), ('discipline-priest', 'Discipline Priest'),
         ('elemental-shaman', 'Elemental Shaman'), ('enhancement-shaman', 'Enhancement Shaman'), ('restoration-shaman', 'Restoration Shaman'),
         ('affliction-warlock', 'Affliction Warlock'), ('demonology-warlock', 'Demonology Warlock'), ('destruction-warlock', 'Destruction Warlock'),
         ('balance-druid', 'Balance Druid'), ('feral-dps-druid', 'Feral (Cat) Druid'), ('feral-tank-druid', 'Feral (Bear) Druid'),
         ('restoration-druid', 'Restoration Druid'),
         ('retribution-paladin', 'Retribution Paladin'), ('protection-paladin', 'Protection Paladin'), ('holy-paladin', 'Holy Paladin')]

D, DETAIL = [], {}
for k, label in NAMES:
    cls = B[k][0]
    fn = M.FN[cls.capitalize()]
    st, b1 = best(fn, k, 'boss')
    if cls == 'paladin':
        ae, b2 = best(fn, k, 'aoe'); aes, b4 = best(fn, k, 'aoe_sus')
    else:
        ae, b2 = best(fn, k, 'aoe', 'elite1'); aes, b4 = best(fn, k, 'aoe_sus', 'elite1_sus')
    if k == 'survival-hunter':
        # the charts let Survival switch to its ranged AoE (engine: the ranged rotation run with the Survival build)
        M.B['beast-mastery-hunter'] = B[k]; M.G['beast-mastery-hunter'] = G[k]
        tal_of(k)
        r_ae = max(fn('beast-mastery-hunter', 'aoe'), fn('beast-mastery-hunter', 'elite1'), key=lambda x: x[0])
        r_aes = max(fn('beast-mastery-hunter', 'aoe_sus'), fn('beast-mastery-hunter', 'elite1_sus'), key=lambda x: x[0])
        r_st = fn('beast-mastery-hunter', 'boss')
        M.B['beast-mastery-hunter'] = B['beast-mastery-hunter']; M.G['beast-mastery-hunter'] = G['beast-mastery-hunter']
        if SURVIVAL_RANGED_ST and r_st[0] > st: st, b1 = r_st
        if r_ae[0] > ae: ae, b2 = r_ae
        if r_aes[0] > aes: aes, b4 = r_aes
    D.append([label, cls, round(st), round(ae), round(aes)])
    DETAIL[k] = dict(st=b1, aoe=b2, aoe_sus=b4)

TD = []
for k, label in (('protection-warrior', 'Protection Warrior'), ('protection-paladin', 'Protection Paladin'),
                 ('feral-tank-druid', 'Feral (Bear) Druid'), ('enhancement-shaman', 'Enhancement Shaman (Rockbiter)')):
    f = M.TANKS[k]
    _K = M.K
    if k == 'protection-paladin':                 # the chart's Paladin tanks with Seal of Fury (its Judgement taunts)
        M.K = lambda spell, cls=None: False if spell == 'Seal of Righteousness' else _K(spell, cls)
    tal_of(k)
    st = f('boss')[0]
    tal_of(k); ae = f('aoe')[0]
    tal_of(k); e1 = f('elite1')[0]
    M.K = _K
    TD.append([label, B[k][0], round(st), round(max(ae, e1))])

HD = []
hr = H.run()
for k, label in (('holy-paladin', 'Holy Paladin'), ('holy-priest', 'Holy Priest'), ('discipline-priest', 'Discipline Priest'),
                 ('restoration-shaman', 'Restoration Shaman'), ('restoration-druid', 'Restoration Druid')):
    v = hr[k]
    HD.append([label, B[k][0], round(v['hps']), (round(v['oom_s']) if v['oom_s'] is not None else None)])   # seconds

print(json.dumps(dict(D=D, HD=HD, TD=TD, detail=DETAIL), default=str))
