"""Check that every talent the model and the chart builds name exists in site/calc/talents.json.

The Build Calculator's talent trees come from site/calc/talents.json. The Python model (site/calc/py), its Lua port
(addon/ForeverToolset/Model) and the DPS Charts' builds (tools/chart_builds.py) name talents by their in-game name.
If a talent is renamed or removed in the trees but one of them still uses the old name, its bonus silently reads 0.

Checks:
  - every talent name read by the Python and the Lua model (T('Name'), tal.get('Name'), tal['Name'],
    get(M.CUR_TAL[1], 'Name')) is a talent of some class in talents.json;
  - every talent in a chart build exists in that build's class, with a rank no higher than its max rank (m).

Exits 1 and names each problem if any check fails. Run by tools/verify.py (ticket class-tuning-dec-2026/02).
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TALENTS = os.path.join(ROOT, 'site', 'calc', 'talents.json')
PY_DIR = os.path.join(ROOT, 'site', 'calc', 'py')
LUA_DIR = os.path.join(ROOT, 'addon', 'ForeverToolset', 'Model')

# A talent read: T('Name' / T("Name", tal.get('Name', tal['Name'], get(M.CUR_TAL[1], "Name".
# Only names that start with a capital letter: lower-case keys are derived values (ret60's tal['crit']).
READS = re.compile(r"""(?:\bT\(\s*|\btal\.get\(\s*|\btal\[\s*|CUR_TAL\[1\],\s*)(['"])([A-Z][^'"]*)\1""")


def load_trees():
    data = json.load(open(TALENTS, encoding='utf-8'))
    by_class = {}
    for cls, trees in data['classes'].items():
        by_class[cls] = {t['n']: t for tree in trees for t in tree['talents']}
    return by_class


def model_reads(folder, suffixes):
    """{name: [file:line, ...]} for every talent name read in the model files."""
    found = {}
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(suffixes):
            continue
        with open(os.path.join(folder, fn), encoding='utf-8') as f:
            for ln, line in enumerate(f, 1):
                for m in READS.finditer(line):
                    found.setdefault(m.group(2), []).append(f'{fn}:{ln}')
    return found


def chart_builds():
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import chart_builds as cb
    return cb.B


def main():
    by_class = load_trees()
    every = set().union(*by_class.values())
    errs = []
    n_model = 0
    for label, folder, suffixes in (('Python model', PY_DIR, ('.py.txt',)), ('Lua model', LUA_DIR, ('.lua',))):
        reads = model_reads(folder, suffixes)
        n_model += len(reads)
        if not reads:
            errs.append(f'{label}: found no talent reads in {os.path.relpath(folder, ROOT)} (has the lookup changed?)')
        for name, where in sorted(reads.items()):
            if name not in every:
                errs.append(f'{label}: talent "{name}" is not in talents.json ({", ".join(where[:3])})')
    builds = chart_builds()
    for key, (cls, build) in sorted(builds.items()):
        tal = by_class.get(cls)
        if tal is None:
            errs.append(f'chart build {key}: class {cls} is not in talents.json')
            continue
        for name, rank in build.items():
            if name not in tal:
                errs.append(f'chart build {key}: talent "{name}" is not a {cls} talent in talents.json')
            elif rank > tal[name]['m']:
                errs.append(f'chart build {key}: "{name}" rank {rank} is over its max rank {tal[name]["m"]}')
    if errs:
        print(f'talents_check: {len(errs)} problem(s)')
        for e in errs:
            print('  ' + e)
        return 1
    print(f'talents_check: ok ({n_model} model talent names, {len(builds)} chart builds)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
