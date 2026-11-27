"""The Build Calculator's model (site/calc/py) for the offline tools: the weapon-pick search (gear_weapons.py) and the
Gear Finder's stat-weight simulation (site/gear/stat_weights_sim.txt).

    import calc_model as CM
    E, M, H = CM.load()                      # engine, model, heal
    tal = CM.truncate(cls, build, L - 9)     # the build at level L (level = 9 + talent points)
    r = E.evaluate(cls.capitalize(), tal, E.gear_profile(items, L), spec=key, results=('st',))
    dps = r['dps']['st']['value']

The model is used only through engine.evaluate (see its docstring): it sets the model's level, talents, gear and fight
mode for every call, so nothing here touches model globals.

The model is served as *.py.txt; load() copies it to a temp folder as .py files and imports it (removed at exit).
"""
import atexit, json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_TAL = None


def load(model_dir=None):
    """Import the model from model_dir (default site/calc/py): returns (engine, model, heal)."""
    model_dir = os.path.abspath(model_dir or os.path.join(ROOT, 'site/calc/py'))
    work = tempfile.mkdtemp(prefix='fts-model-')
    atexit.register(shutil.rmtree, work, True)
    for f in os.listdir(model_dir):
        shutil.copy(os.path.join(model_dir, f), os.path.join(work, f[:-4] if f.endswith('.py.txt') else f))
    sys.path.insert(0, work)
    import engine, model, heal
    return engine, model, heal


def truncate(cls, tal, n):
    """A 51-point build's talents in tree order (top rows first), cut to n points: the build at a lower level."""
    global _TAL
    if _TAL is None: _TAL = json.load(open(os.path.join(ROOT, 'site/calc/talents.json'), encoding='utf-8'))['classes']
    rows = {t['n']: t['r'] for tr in _TAL[cls] for t in tr['talents']}
    out, left = {}, n
    for k, v in sorted(tal.items(), key=lambda kv: rows.get(kv[0], 9)):
        if left <= 0: break
        take = min(v, left); out[k] = take; left -= take
    return out


def items_from(g):
    """The weapon search's gear list from a gear_rank.bis() result: every stat on one 'Body' item, plus the weapons.
    (No ranged weapon and an off-hand typed 'Sword', as the original weapon search did.)"""
    items = [dict(slot='Body', stats={k: v for k, v in g['stats'].items() if k != 'weapon_dps'})]
    mh = g['mh']; items.append(dict(slot='Main Hand', equip='Two-Hand' if mh['twohand'] else 'One-Hand', type=mh['type'],
                                    stats={'weapon_dps': mh['dps']}, speed=mh['speed']))
    if g.get('oh'): items.append(dict(slot='Off Hand', equip='One-Hand', type='Sword', stats={'weapon_dps': g['oh']['dps']}, speed=g['oh']['speed']))
    if g.get('shield'): items.append(dict(slot='Off Hand', equip='Off Hand (Shield)', type='Shield', stats={}))
    return items
