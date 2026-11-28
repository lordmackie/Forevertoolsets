"""Check that the Lua port's E.gear_cap equals the Python model's engine.gear_cap (the Gear Finder's caps from gear).

usage: python tools/gear_cap_check.py        (needs Lua 5.1: $LUA, or lua / luajit on PATH)
For every spec at every level 10-60, with its DPS Charts build cut to the level's talent points (as the stat-weight
simulation uses it), it computes the caps in Python, then runs tools/gear_cap_check.lua, which loads the addon's model
files and compares. Prints the differences and exits 1 if there are any. regen.py runs it in the model stage's gate.
"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import calc_model as CM
from chart_builds import B as BUILDS

E, _, _ = CM.load()
cases = []
for key, (cls, tal) in BUILDS.items():
    for L in range(10, 61):
        t = CM.truncate(cls, tal, L - 9)
        cases.append(dict(cls=cls.capitalize(), spec=key, level=L, talents=t, cap=E.gear_cap(cls.capitalize(), t, key)))

lua = next((c for c in (os.environ.get('LUA'), r'C:\Program Files (x86)\Lua\5.1\lua.exe', shutil.which('lua5.1'),
                        shutil.which('luajit'), shutil.which('lua')) if c and os.path.exists(c)), None)
if not lua: sys.exit('Lua 5.1 not found ($LUA, or lua / luajit on PATH)')
tmp = tempfile.mkdtemp(prefix='fts-capcheck-')
try:
    job = os.path.join(tmp, 'cases.json')
    json.dump(cases, open(job, 'w', encoding='utf-8'))
    sys.exit(subprocess.run([lua, os.path.join(HERE, 'gear_cap_check.lua'), job], cwd=ROOT).returncode)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
