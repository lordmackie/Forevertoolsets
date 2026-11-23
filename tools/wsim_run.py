"""Run the original gf_weapons.py unchanged except for its cloud folder paths.

usage: python tools/wsim_run.py <model src dir> <gear data.json> <out wsim.json>
Copies the model (*.py.txt -> .py), bis.py, builds.py and gf_weapons.py from E:/Claude/Forever Tool Set into a fresh
work dir, rewrites only the hard-coded /home/claude paths, and runs gf_weapons.py there.
"""
import os, shutil, subprocess, sys, tempfile

src, data, out = (os.path.abspath(a) for a in sys.argv[1:4])
proj = 'E:/Claude/Forever Tool Set'
repo = 'E:/Claude/Forevertoolset/Forevertoolsets'
work = tempfile.mkdtemp(prefix='fts-wsim-')
for f in os.listdir(src):
    shutil.copy(os.path.join(src, f), os.path.join(work, f[:-4] if f.endswith('.py.txt') else f))


def patched(name, subs):
    s = open(os.path.join(proj, name), encoding='utf-8').read()
    for a, b in subs:
        assert s.count(a) == 1, (name, a)
        s = s.replace(a, b)
    open(os.path.join(work, name), 'w', encoding='utf-8').write(s)


patched('bis.py', [("'/home/claude/gear/v3/data.json'", repr(data))])
patched('builds.py', [("'/home/claude/allclass/talents9.json'", repr(os.path.join(proj, 'talents9.json')))])
patched('gf_weapons.py', [
    ("sys.path.insert(0, '/home/claude/allspec'); sys.path.insert(0, '/home/claude/calc/py')", f"sys.path.insert(0, {work!r})"),
    ("'/home/claude/calc/site/talents.json'", repr(os.path.join(repo, 'site/calc/talents.json'))),
    ("'/home/claude/gear/wsim/wsim.json'", repr(out)),
])
sys.exit(subprocess.call([sys.executable, 'gf_weapons.py'], cwd=work))
