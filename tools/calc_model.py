"""The Build Calculator's model (site/calc/py) for the offline tools: the weapon-pick search (gear_weapons.py) and the
Gear Finder's stat-weight simulation (site/gear/stat_weights_sim.txt).

    import calc_model as CM
    E, M, H = CM.load()                      # engine, model, heal (model.MODE 'elite', the calculator's fight)
    CM.set_character(key, L, CM.truncate(cls, build, L - 9), prof)
    dps = E.FN[cls](key, 'boss')[0]

The model is served as *.py.txt; load() copies it to a temp folder as .py files and imports it (removed at exit).
"""
import atexit, json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_TAL = None


def load(model_dir=None, chart=False):
    """Import the model from model_dir (default site/calc/py). chart=True: the DPS Charts' fight (MODE 'chart')."""
    model_dir = os.path.abspath(model_dir or os.path.join(ROOT, 'site/calc/py'))
    work = tempfile.mkdtemp(prefix='fts-model-')
    atexit.register(shutil.rmtree, work, True)
    for f in os.listdir(model_dir):
        shutil.copy(os.path.join(model_dir, f), os.path.join(work, f[:-4] if f.endswith('.py.txt') else f))
    sys.path.insert(0, work)
    import engine, model, heal
    if chart: model.MODE = 'chart'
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


def set_character(key, L, tal, prof):
    """Make the model's spec `key` a level-L character with these talents and this gear profile (engine.gear_profile)."""
    import model as M
    from chart_builds import B
    M.set_level(L); M.CUR_TAL[0] = tal
    M.B[key] = (B[key][0], tal); M.G[key] = prof


def items_from(g):
    """The weapon search's gear list from a gear_rank.bis() result: every stat on one 'Body' item, plus the weapons.
    (No ranged weapon and an off-hand typed 'Sword', as the original weapon search did.)"""
    items = [dict(slot='Body', stats={k: v for k, v in g['stats'].items() if k != 'weapon_dps'})]
    mh = g['mh']; items.append(dict(slot='Main Hand', equip='Two-Hand' if mh['twohand'] else 'One-Hand', type=mh['type'],
                                    stats={'weapon_dps': mh['dps']}, speed=mh['speed']))
    if g.get('oh'): items.append(dict(slot='Off Hand', equip='One-Hand', type='Sword', stats={'weapon_dps': g['oh']['dps']}, speed=g['oh']['speed']))
    if g.get('shield'): items.append(dict(slot='Off Hand', equip='Off Hand (Shield)', type='Shield', stats={}))
    return items
