"""The Build Calculator's model (site/calc/py) for the offline tools: the weapon-pick search (gear_weapons.py) and the
Gear Finder's stat-weight simulation (site/gear/stat_weights_sim.txt).

    import calc_model as CM
    E, M, H = CM.load()                      # engine, model, heal
    tal = CM.truncate(cls, build, L - 9)     # the build at level L (level = 9 + talent points)
    r = E.evaluate(cls.capitalize(), tal, E.gear_profile(items, L), spec=key, results=('st',))
    dps = r['dps']['st']['value']

The model is used only through engine.evaluate (see its docstring): it sets the model's level, talents, gear and fight
mode for every call, so nothing here touches model globals.

The model is served as *.py.txt. Its files are listed once, in site/calc/py/manifest.json (the calculator page reads the
same list); load() copies the listed files to a temp folder (a .py.txt file is written out as .py, every other file
keeps its name) and imports the model from there (removed at exit). The folder must hold exactly the listed files plus
manifest.json, so every offline tool also checks the manifest. Each load() is a fresh import, so one process can load
two model folders in turn (golden.py --src).

Run the model by hand (from the repo root):
    py -c "import sys,json; sys.path.insert(0,'tools'); import calc_model as CM; E,_,_=CM.load(); print(E.calculate(json.dumps({'cls':'Mage','talents':{},'gear':[],'role':'dps'})))"
"""
import atexit, importlib, json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_TAL = None
_WORK = None                      # the temp folder of the last load(), on sys.path until the next one


def load(model_dir=None):
    """Import the model from model_dir (default site/calc/py), fresh: returns (engine, model, heal).
    Copies the files site/calc/py/manifest.json lists; raises if one is missing, or if the folder holds a file the
    manifest doesn't list."""
    global _WORK
    model_dir = os.path.abspath(model_dir or os.path.join(ROOT, 'site/calc/py'))
    files = json.load(open(os.path.join(model_dir, 'manifest.json'), encoding='utf-8'))
    have = set(os.listdir(model_dir)) - {'manifest.json'}
    missing, extra = [f for f in files if f not in have], sorted(have - set(files))
    if missing or extra:
        raise RuntimeError(f'{model_dir}: manifest.json does not match the folder'
                           + (f'; missing: {", ".join(missing)}' if missing else '')
                           + (f'; not listed: {", ".join(extra)}' if extra else ''))
    work = tempfile.mkdtemp(prefix='fts-model-')
    atexit.register(shutil.rmtree, work, True)
    for f in files:
        shutil.copy(os.path.join(model_dir, f), os.path.join(work, f[:-4] if f.endswith('.py.txt') else f))
    if _WORK in sys.path: sys.path.remove(_WORK)
    for f in files:
        if f.endswith('.py.txt'): sys.modules.pop(f[:-7], None)
    sys.path.insert(0, work)
    _WORK = work
    importlib.invalidate_caches()
    engine, model, heal = (importlib.import_module(m) for m in ('engine', 'model', 'heal'))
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
