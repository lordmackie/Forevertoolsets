"""Regenerate the DPS Charts arrays (D, HD, TD) from the model, the chart builds and the chart gear.

usage: python tools/run_charts.py [model src dir, default site/calc/py] [--gear FILE] [--write]
  Builds: tools/chart_builds.py (checked against tools/data/talents9.json). Gear: tools/data/chart_gear60.json, the
  Gear Finder's level-60 best in slot with Combat Rogue's main hand changed to Grand Marshal's Right Hand Blade
  (Nov 23, 2026, after a chart-mode weapon search: tools/gear_weapons.py --chart). Survival Hunters use their ranged
  rotation in single target when it does more (owner's decision of Nov 23, 2026).
Prints JSON {D: [...], HD: [...], TD: [...]} with the same rows and order as site/charts/index.html.
--write  instead replaces the page's three array lines (found by their `const D=` / `HD=` / `TD=` prefix) in place;
         everything else stays byte-identical. When a number changes it reminds you to review the page's
         "How these numbers were made" section. tools/regen.py runs this as its `charts` stage.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
args = sys.argv[1:]
GEAR = os.path.abspath(args[args.index('--gear') + 1]) if '--gear' in args else os.path.join(HERE, 'data', 'chart_gear60.json')
pos = [a for i, a in enumerate(args) if not a.startswith('-') and a != 'survival-ranged-st' and (i == 0 or args[i - 1] != '--gear')]
src = os.path.abspath(pos[0] if pos else os.path.join(ROOT, 'site', 'calc', 'py'))
SURVIVAL_RANGED = True      # Survival Hunters use their ranged rotation when it does more (owner's decision of Nov 23, 2026)

# the model: loaded through calc_model (copies *.py.txt out and imports it)
sys.path.insert(0, HERE)
import calc_model as CM
import classes as CL        # the class and spec tables (tools/data/classes.json)
E, M, H = CM.load(src)

import chart_builds
B = chart_builds.B
bad = {k: chart_builds.check(k)[0] for k in B if chart_builds.check(k)[0]}
if bad: print('ILLEGAL BUILDS', bad, file=sys.stderr)
G = json.load(open(GEAR, encoding='utf-8'))


def chart(k, results):
    """One chart spec in the DPS Charts' fight (chart mode: a level-63 boss), playing its own rotation."""
    cls, tal = B[k]
    return E.evaluate(cls.capitalize(), tal, G[k], spec=k, mode='chart', results=results, survival_ranged=SURVIVAL_RANGED)


NAMES = [(k, s['label']) for k, s in CL.SPECS.items()]   # the chart rows, in order (tools/data/classes.json)

D, DETAIL = [], {}
for k, label in NAMES:
    d = chart(k, ('st', 'aoe', 'aoe_sus'))['dps']
    D.append([label, B[k][0], round(d['st']['value']), round(d['aoe']['value']), round(d['aoe_sus']['value'])])
    DETAIL[k] = dict(st=d['st']['breakdown'], aoe=d['aoe']['breakdown'], aoe_sus=d['aoe_sus']['breakdown'])

TD = []
for k, label in (('protection-warrior', 'Protection Warrior'), ('protection-paladin', 'Protection Paladin'),
                 ('feral-tank-druid', 'Feral (Bear) Druid'), ('enhancement-shaman', 'Enhancement Shaman (Rockbiter)')):
    t = chart(k, ('tps',))['tps']
    TD.append([label, B[k][0], round(t['st']['value']), round(t['aoe']['value'])])

HD = []
for k, label in (('holy-paladin', 'Holy Paladin'), ('holy-priest', 'Holy Priest'), ('discipline-priest', 'Discipline Priest'),
                 ('restoration-shaman', 'Restoration Shaman'), ('restoration-druid', 'Restoration Druid')):
    h = chart(k, ('hps',))['hps']
    HD.append([label, B[k][0], round(round(h['value'], 1)), (round(h['oom_s']) if h['oom_s'] is not None else None)])   # seconds

PAGE = os.path.join(ROOT, 'site', 'charts', 'index.html')


def write_page(arrays, page=PAGE):
    """Replace the `  const D=[...];` / `HD=` / `TD=` lines of the charts page; returns the names whose line changed."""
    text = open(page, encoding='utf-8', newline='').read()
    lines = text.split('\n')
    changed = []
    for name, rows in arrays.items():
        prefix = '  const %s=' % name
        at = [i for i, l in enumerate(lines) if l.startswith(prefix)]
        if len(at) != 1: sys.exit('%s: expected one line starting %r, found %d' % (page, prefix, len(at)))
        new = prefix + json.dumps(rows, separators=(',', ':'), ensure_ascii=False) + ';'
        if lines[at[0]] != new: lines[at[0]] = new; changed.append(name)
    if changed: open(page, 'w', encoding='utf-8', newline='').write('\n'.join(lines))
    return changed


if '--write' in args:
    changed = write_page(dict(D=D, HD=HD, TD=TD))
    if changed:
        print('site/charts/index.html: rewrote', ', '.join(changed))
        print('REVIEW: the numbers changed; check the page\'s "How these numbers were made" section still matches.')
    else:
        print('site/charts/index.html: unchanged')
else:
    print(json.dumps(dict(D=D, HD=HD, TD=TD, detail=DETAIL), default=str))
