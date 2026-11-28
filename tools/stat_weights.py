"""Run the Gear Finder's stat-weight simulation (site/gear/stat_weights_sim.txt) from the repository.

usage: python tools/stat_weights.py [data.json] [--write] [--specs a,b] [--levels 10,60]
  data.json defaults to site/gear/data.json. Without --write: writes stat_weights.json (the 28 specs) to the current
  folder, to compare. With --write: replaces "specs" in data.json; everything else, and every unchanged weight set,
  stays byte-identical. After the weights change, rerun the weapon picks (tools/gear_weapons.py), then the weights
again (the character wears the simulated weapons), until picks and weights stop changing: tools/regen.py weights
runs that loop, always from the committed data.json.
The simulation is published on the site as a .txt file; this loads it as a module with tools/ (gear_rank, calc_model, chart_builds) importable.
--specs / --levels run only those (for testing; not with --write).
"""
import os, sys, types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
path = os.path.join(ROOT, 'site', 'gear', 'stat_weights_sim.txt')
mod = types.ModuleType('stat_weights_sim'); mod.__file__ = path
exec(compile(open(path, encoding='utf-8').read(), path, 'exec'), mod.__dict__)
argv = sys.argv[1:]
VALUED = ('--specs', '--levels')                 # options that take a value
if not [a for i, a in enumerate(argv) if not a.startswith('--') and (i == 0 or argv[i - 1] not in VALUED)]:
    argv = [os.path.join(ROOT, 'site', 'gear', 'data.json')] + argv
mod.main(argv)
