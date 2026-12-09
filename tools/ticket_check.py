"""Check the tickets in .scratch/ (git-ignored, so only on a clone that has them).

    py tools/ticket_check.py              # check every .scratch/<feature>/issues/*.md and .scratch/PRIORITY.md
    py tools/ticket_check.py --self-test  # run the checks on small made-up tickets; never reads .scratch/

Rules (docs/agents/issue-tracker.md). Every failure is an error; there are no warnings.
- Every ticket: a `Status:` line whose first word is a value from docs/agents/triage-labels.md.
- Open tickets (not done or wontfix): a row in .scratch/PRIORITY.md whose Status column has the same value, and a
  `Depends on:` line that starts with `none` or a comma list of refs `<folder>/<NN>` naming real tickets. Text after
  a `;` or inside parentheses is free.
- done and wontfix tickets: no row in PRIORITY.md.
- ready-for-agent and ready-for-human tickets: a `Grilled:` date, a `## Decisions` section and a valid block under
  `## Expected changes` (a fence tagged `expected`, see parse_expected). A fast-lane ticket (`lane: fast` in the
  block) needs no `Grilled:` line; its block must pass the fast-lane test (lane_errors).
- Every PRIORITY.md row names a ticket file that exists, once.

With no .scratch/ folder (CI, a fresh clone) it says so and exits 0.
tools/verify.py imports read_expected to read a ticket's Expected changes block, so a `lane: fast` block that breaks
the fast-lane test fails there too, locally and in CI.
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRATCH = os.path.join(ROOT, '.scratch')
LABELS_DOC = os.path.join(ROOT, 'docs', 'agents', 'triage-labels.md')
CLASSES_JSON = os.path.join(ROOT, 'tools', 'data', 'classes.json')

CLOSED = {'done', 'wontfix'}
READY = {'ready-for-agent', 'ready-for-human'}
SPEC_KEYS = ('golden', 'charts', 'gear')   # values: all, none, or spec keys with an optional level range
KEYS = ('files',) + SPEC_KEYS + ('pages', 'lane')  # files: globs of hand-edited files; pages: page view globs (none,
                                                   # all); lane: `fast` or missing
MAX_LEVEL = 60

# The fast lane (agent-review/10): a ticket whose block says `lane: fast` skips the grilling. Its `files:` globs may
# reach none of these: the site and the addon, and the guard rails (how agents are checked). The one list: verify.py
# reads it from here.
FAST_LANE_SITE = ('site/**', 'addon/**')
GUARD_RAILS = ('.claude/**', '.github/**', 'CLAUDE.md', 'tools/verify.py', 'tools/review.py', 'tools/ticket_check.py',
               'tools/regen.py', 'tools/golden/**', 'tools/data/regen_stamp.json')


def load_statuses(path=LABELS_DOC):
    """The allowed Status values: the first column of the table in triage-labels.md."""
    with open(path, encoding='utf-8') as f:
        values = re.findall(r'^\|\s*`([a-z-]+)`\s*\|', f.read(), re.M)
    if not values:
        raise SystemExit(f'ticket_check: no Status values found in {path}')
    return set(values)


def load_spec_keys(path=CLASSES_JSON):
    with open(path, encoding='utf-8') as f:
        return set(json.load(f)['specs'])


# ---- reading one ticket ----

def header(text):
    """The lines before the first `## ` heading, where Status, Grilled and Depends on live."""
    out = []
    for line in text.splitlines():
        if line.startswith('## '):
            break
        out.append(line)
    return out


def field(text, name):
    """The value of the first `name:` line in the header, or None."""
    for line in header(text):
        if line.startswith(name + ':'):
            return line[len(name) + 1:].strip()
    return None


def section(text, title):
    """The lines under the first `## <title>` or `## <title> (...)` heading, up to the next `## `; None if there is
    none. Headings inside code fences do not count."""
    out, fence = None, None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r'`{3,}', s)
        if m and fence is None:
            fence = m.group(0)
        elif m and s == m.group(0) and len(s) >= len(fence):
            fence = None
        elif fence is None and line.startswith('## '):
            if out is not None:
                break
            head = line[3:].strip()
            if head == title or head.startswith(title + ' ('):
                out = []
            continue
        if out is not None:
            out.append(line)
    return out


def strip_parens(s):
    while True:
        t = re.sub(r'\([^()]*\)', '', s)
        if t == s:
            return s
        s = t


REF = re.compile(r'^([a-z0-9][a-z0-9-]*)/(\d{2,})$')


def parse_depends(value):
    """`Depends on:` -> (refs, errors). refs is a list of (folder, NN); [] for none."""
    head = strip_parens(value).split(';', 1)[0].strip()
    if head == 'none':
        return [], []
    if not head:
        return [], ['starts with neither `none` nor a ref like `model-fixes/13`']
    refs, errors = [], []
    for item in (p.strip() for p in head.split(',')):
        m = REF.match(item)
        if m:
            refs.append((m.group(1), m.group(2)))
        else:
            errors.append(f'`{item}` is not `none` or a ref like `model-fixes/13` (put other text after a `;`)')
    return refs, errors


def parse_expected(text, spec_keys):
    """The ticket's Expected changes block -> (block, errors).

    The block is the one fence tagged `expected` under `## Expected changes`: one `key: value` line per key, values
    separated by commas. Keys: files (globs, or none), golden, charts, gear (all, none, or spec keys from
    tools/data/classes.json, each with an optional level or level range: `beast-mastery-hunter 40-60`), pages (all,
    none, or page view names from tools/page_snapshot.mjs, `*` allowed: `calc/*`, `charts/dps`).
    A missing key means nothing in it may move.

    block maps every key in KEYS but lane to: 'all', or a list ([] for none or a missing key). files and pages list
    globs; the spec keys list (spec, low, high) with 1-60 when no levels are given. lane is 'fast' or None; a fast
    block that breaks the fast-lane test is an error (lane_errors).
    """
    lines = section(text, 'Expected changes')
    if lines is None:
        return None, ['no `## Expected changes` section']
    fences, cur = [], None
    for line in lines:
        s = line.strip()
        if cur is None:
            if s == '```expected':
                cur = []
        elif s.startswith('```'):
            fences.append(cur)
            cur = None
        else:
            cur.append(s)
    if cur is not None:
        return None, ['the ```expected fence is not closed']
    if len(fences) != 1:
        return None, [f'needs one ```expected fence under `## Expected changes`, found {len(fences)}']

    block, errors, seen = {k: [] for k in KEYS}, [], set()
    block['lane'] = None
    for s in fences[0]:
        if not s:
            continue
        key, sep, value = s.partition(':')
        key, value = key.strip(), value.strip()
        if not sep:
            errors.append(f'`{s}` is not a `key: value` line')
            continue
        if key not in KEYS:
            errors.append(f'unknown key `{key}` (allowed: {", ".join(KEYS)})')
            continue
        if key in seen:
            errors.append(f'`{key}` is given twice')
            continue
        seen.add(key)
        items = [p.strip() for p in value.split(',')]
        if not value or '' in items:
            errors.append(f'`{key}` has an empty value (write `none`)')
            continue
        if len(items) > 1 and ({'none', 'all'} & set(items)):
            errors.append(f'`{key}`: `none` and `all` stand alone')
            continue
        if key == 'lane':
            if items == ['fast']:
                block[key] = 'fast'
            else:
                errors.append(f'`lane`: `{value}` is not `fast` (leave the line out for a grilled ticket)')
            continue
        if items == ['none']:
            continue
        if key == 'files':
            if items == ['all']:
                errors.append('`files: all` is not allowed; list the globs')
            else:
                block[key] = items
            continue
        if items == ['all']:
            block[key] = 'all'
            continue
        if key == 'pages':
            bad = [i for i in items if not re.fullmatch(r'[A-Za-z0-9*][A-Za-z0-9*/.@-]*', i)]
            if bad:
                errors.append(f'`pages`: `{bad[0]}` is not a page view name or glob (like `calc/*` or `charts/dps`)')
            else:
                block[key] = items
            continue
        out = []
        for item in items:
            m = re.fullmatch(r'([a-z-]+)(?:\s+(\d+)(?:-(\d+))?)?', item)
            if not m:
                errors.append(f'`{key}`: `{item}` is not a spec key with an optional level range')
                continue
            spec, lo, hi = m.group(1), m.group(2), m.group(3)
            if spec not in spec_keys:
                errors.append(f'`{key}`: unknown spec key `{spec}` (see tools/data/classes.json)')
                continue
            lo = int(lo) if lo else 1
            hi = int(hi) if hi else (lo if m.group(2) else MAX_LEVEL)
            if not (1 <= lo <= hi <= MAX_LEVEL):
                errors.append(f'`{key}`: `{item}` is outside levels 1-{MAX_LEVEL}')
                continue
            out.append((spec, lo, hi))
        block[key] = out
    if not errors:
        errors += lane_errors(block)
    return block, errors


def _glob_tokens(g):
    """A path glob as tokens, read as verify.py's glob_re does: `*` and `?` stay inside one folder, `**` crosses."""
    out, i = [], 0
    while i < len(g):
        if g.startswith('**', i):
            out.append('**')
            i += 2
        else:
            out.append(g[i])
            i += 1
    return out


def _glob_walk(tokens, text):
    """The token positions a glob can be at after reading text (a set; empty once it cannot match)."""
    def close(states):
        todo, seen = list(states), set(states)
        while todo:
            i = todo.pop()
            if i < len(tokens) and tokens[i] in ('*', '**') and i + 1 not in seen:
                seen.add(i + 1)
                todo.append(i + 1)
        return seen
    states = close({0})
    for c in text:
        nxt = set()
        for i in states:
            if i >= len(tokens):
                continue
            t = tokens[i]
            if t == '**' or (t == '*' and c != '/'):
                nxt.add(i)
            elif (t == '?' and c != '/') or t == c:
                nxt.add(i + 1)
        states = close(nxt)
        if not states:
            break
    return states


def glob_reaches(glob, rail):
    """Can a `files:` glob match a path the rail covers? A rail is a file path or a folder ending in `/**`."""
    tokens = _glob_tokens(glob)
    if rail.endswith('/**'):
        return bool(_glob_walk(tokens, rail[:-2]))       # still matching after `folder/`: some path under it fits
    return len(tokens) in _glob_walk(tokens, rail)


def lane_errors(block):
    """Errors for a `lane: fast` block that breaks the fast-lane test (agent-review/10, decision 1); [] otherwise."""
    if block.get('lane') != 'fast':
        return []
    errors = [f'`lane: fast` needs `{k}: none`' for k in SPEC_KEYS + ('pages',) if block[k]]
    for g in block['files']:
        hit = next((r for r in FAST_LANE_SITE + GUARD_RAILS if glob_reaches(g, r)), None)
        if hit:
            what = 'the site or the addon' if hit in FAST_LANE_SITE else 'a guard rail'
            errors.append(f'`lane: fast`: `files:` entry `{g}` reaches {what} (`{hit}`); that ticket must be grilled')
    return errors


def read_expected(path, spec_keys=None):
    """A ticket file's Expected changes block (see parse_expected). Raises ValueError if it is missing or invalid."""
    with open(path, encoding='utf-8') as f:
        text = f.read()
    block, errors = parse_expected(text, load_spec_keys() if spec_keys is None else spec_keys)
    if errors:
        raise ValueError(f'{path}: ' + '; '.join(errors))
    return block


def _is_date(value):
    """Does value start with a real date, YYYY-MM-DD?"""
    if not re.match(r'\d{4}-\d{2}-\d{2}\b', value):
        return False
    try:
        datetime.date.fromisoformat(value[:10])
        return True
    except ValueError:
        return False


# ---- PRIORITY.md ----

def parse_priority(text):
    """Rows of every table whose header has Ticket and Status columns -> (rows, errors); rows maps ticket path to its
    Status label."""
    rows, errors, cols = {}, [], None
    for line in text.splitlines():
        if not line.startswith('|'):
            cols = None
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if cols is None:
            cols = (cells.index('Ticket'), cells.index('Status')) if {'Ticket', 'Status'} <= set(cells) else ()
            continue
        if not cols or set(''.join(cells)) <= set('-: '):
            continue
        if len(cells) <= max(cols):
            errors.append(f'PRIORITY.md: row with too few columns: {line.strip()[:80]}')
            continue
        m = re.fullmatch(r'`([^`]+\.md)`', cells[cols[0]])
        if not m:
            errors.append(f'PRIORITY.md: row without a ticket path: {line.strip()[:80]}')
            continue
        path = m.group(1)
        if path in rows:
            errors.append(f'PRIORITY.md: `{path}` is listed twice')
        rows[path] = (cells[cols[1]].split() or [''])[0]
    return rows, errors


# ---- every ticket ----

def check(tickets, priority, statuses, spec_keys):
    """tickets maps paths under .scratch/ (`<folder>/issues/<NN>-<slug>.md`) to their text; priority is the text of
    PRIORITY.md. Returns the list of errors."""
    errors = []
    rows, perr = parse_priority(priority)
    errors += perr
    for path in rows:
        if path not in tickets:
            errors.append(f'PRIORITY.md: `{path}` is not a ticket file')

    def exists(folder, nn):
        return any(p.startswith(f'{folder}/issues/{nn}-') for p in tickets)

    for path in sorted(tickets):
        text = tickets[path]

        def bad(msg):
            errors.append(f'{path}: {msg}')

        status = field(text, 'Status')
        if status is None:
            bad('no `Status:` line')
            continue
        label = (status.split() or [''])[0]
        if label not in statuses:
            bad(f'Status `{label}` is not one of {", ".join(sorted(statuses))}')
            continue

        if label in CLOSED:
            if path in rows:
                bad(f'is {label} but still has a row in PRIORITY.md')
            continue

        if path not in rows:
            bad('is open but has no row in PRIORITY.md')
        elif rows[path] != label:
            bad(f'Status is `{label}` but PRIORITY.md says `{rows[path]}`')

        deps = field(text, 'Depends on')
        if deps is None:
            bad('no `Depends on:` line')
        else:
            refs, derr = parse_depends(deps)
            for e in derr:
                bad(f'Depends on: {e}')
            for folder, nn in refs:
                if not exists(folder, nn):
                    bad(f'Depends on: `{folder}/{nn}` names no ticket (no {folder}/issues/{nn}-*.md)')

        if label in READY:
            grilled = field(text, 'Grilled')
            block, xerr = parse_expected(text, spec_keys)
            if grilled is None and (block or {}).get('lane') != 'fast':   # a broken fast block fails on its own
                bad(f'is {label} but has no `Grilled:` line')
            elif grilled is not None and not _is_date(grilled):
                bad(f'Grilled: `{grilled}` does not start with a date (YYYY-MM-DD)')
            if section(text, 'Decisions') is None:
                bad(f'is {label} but has no `## Decisions` section')
            for e in xerr:
                bad(f'Expected changes: {e}')
    return errors


def read_scratch(scratch):
    tickets = {}
    for full in glob.glob(os.path.join(scratch, '*', 'issues', '*.md')):
        rel = os.path.relpath(full, scratch).replace(os.sep, '/')
        with open(full, encoding='utf-8') as f:
            tickets[rel] = f.read()
    ppath = os.path.join(scratch, 'PRIORITY.md')
    priority = open(ppath, encoding='utf-8').read() if os.path.exists(ppath) else ''
    return tickets, priority


# ---- self-test ----

GOOD_READY = """# 01: Ready one

Status: ready-for-agent
Grilled: 2026-12-08
Depends on: b/02 (its format, and more), b/03; confirm live first

## Decisions (grilling, 2026-12-08)

1. Something.

## Expected changes

- Plain bullets for people.

```expected
files: tools/x.py, docs/*.md
golden: beast-mastery-hunter 40-60, arms-warrior
charts: all
```

## Comments
"""
GOOD_OPEN = "# 02: Open one\n\nStatus: needs-triage\nDepends on: none; needs a reading (in game)\n\n## Problem\n"
GOOD_OPEN3 = "# 03: Open three\n\nStatus: needs-info\nDepends on: none\n"
GOOD_DONE = "# 04: Done one\n\nStatus: done (PR #1, merged 2026-12-01)\n"
GOOD_PRIORITY = """# Ticket priority

| # | Ticket | Summary | Status | Depends on |
|---|---|---|---|---|
| A1 | `a/issues/01-ready.md` | x | ready-for-agent | 2, 3 |

| # | Ticket | Summary | Status | Depends on |
|---|---|---|---|---|
| 1 | `b/issues/02-open.md` | x | needs-triage | none |
| 2 | `b/issues/03-open.md` | x | needs-info | none |
"""


def _good():
    return {'a/issues/01-ready.md': GOOD_READY, 'b/issues/02-open.md': GOOD_OPEN,
            'b/issues/03-open.md': GOOD_OPEN3, 'b/issues/04-done.md': GOOD_DONE}, GOOD_PRIORITY


def _case(edit_ticket=None, path='a/issues/01-ready.md', edit_priority=None):
    tickets, priority = _good()
    if edit_ticket:
        tickets[path] = edit_ticket(tickets[path])
    if edit_priority:
        priority = edit_priority(priority)
    return tickets, priority


def _swap(old, new):
    def f(text):
        assert old in text, old
        return text.replace(old, new)
    return f


def _fast(files='tools/x.py, docs/*.md', extra=''):
    """GOOD_READY as a fast-lane ticket: no Grilled line, a `lane: fast` block."""
    def f(text):
        old = 'files: tools/x.py, docs/*.md\ngolden: beast-mastery-hunter 40-60, arms-warrior\ncharts: all\n'
        assert old in text
        return text.replace('Grilled: 2026-12-08\n', '').replace(old, f'files: {files}\nlane: fast\n{extra}')
    return f


def self_test():
    statuses = {'needs-triage', 'needs-info', 'ready-for-agent', 'ready-for-human', 'wontfix', 'done'}
    specs = {'beast-mastery-hunter', 'arms-warrior'}
    row1 = '| A1 | `a/issues/01-ready.md` | x | ready-for-agent | 2, 3 |\n'
    cases = [
        ('missing Status line', _case(_swap('Status: ready-for-agent\n', '')), 'no `Status:` line'),
        ('unknown Status', _case(_swap('ready-for-agent\n', 'ready\n')), 'Status `ready` is not one of'),
        ('open ticket not in PRIORITY', _case(edit_priority=_swap(row1, '')), 'has no row in PRIORITY.md'),
        ('PRIORITY Status differs', _case(edit_priority=_swap('| ready-for-agent |', '| needs-triage |')),
         'PRIORITY.md says `needs-triage`'),
        ('done ticket still in PRIORITY',
         _case(edit_priority=lambda p: p + '| 3 | `b/issues/04-done.md` | x | done | none |\n'),
         'is done but still has a row'),
        ('PRIORITY row for no file',
         _case(edit_priority=lambda p: p + '| 3 | `b/issues/09-gone.md` | x | needs-triage | none |\n'),
         '`b/issues/09-gone.md` is not a ticket file'),
        ('ticket listed twice', _case(edit_priority=lambda p: p + row1), 'is listed twice'),
        ('missing Depends on', _case(_swap('Depends on: none\n', ''), 'b/issues/03-open.md'), 'no `Depends on:` line'),
        ('Depends on a bare number', _case(_swap('Depends on: none\n', 'Depends on: 02 (format)\n'), 'b/issues/03-open.md'),
         '`02` is not `none` or a ref'),
        ('Depends on text first', _case(_swap('Depends on: none\n', 'Depends on: confirm live\n'), 'b/issues/03-open.md'),
         '`confirm live` is not `none` or a ref'),
        ('Depends on a missing ticket', _case(_swap('b/03;', 'b/07;')), '`b/07` names no ticket'),
        ('ready without Grilled', _case(_swap('Grilled: 2026-12-08\n', '')), 'has no `Grilled:` line'),
        ('Grilled without a date', _case(_swap('Grilled: 2026-12-08', 'Grilled: yes')), 'does not start with a date'),
        ('ready without Decisions', _case(_swap('## Decisions (grilling, 2026-12-08)', '## Notes')),
         'has no `## Decisions` section'),
        ('ready without Expected changes', _case(_swap('## Expected changes', '## Effect')),
         'no `## Expected changes` section'),
        ('no expected fence', _case(_swap('```expected', '```text')), 'found 0'),
        ('fence not closed', _case(_swap('charts: all\n```', 'charts: all\n')), 'fence is not closed'),
        ('unknown key', _case(_swap('charts: all', 'pagez: all')), 'unknown key `pagez`'),
        ('unknown spec key', _case(_swap('arms-warrior\n', 'arms-warior\n')), 'unknown spec key `arms-warior`'),
        ('level out of range', _case(_swap('40-60', '40-70')), 'outside levels 1-60'),
        ('levels reversed', _case(_swap('40-60', '60-40')), 'outside levels 1-60'),
        ('key twice', _case(_swap('charts: all', 'golden: none')), '`golden` is given twice'),
        ('empty value', _case(_swap('charts: all', 'charts:')), 'empty value'),
        ('all mixed with a spec', _case(_swap('charts: all', 'charts: all, arms-warrior')), 'stand alone'),
        ('not a key: value line', _case(_swap('charts: all', 'charts all')), 'is not a `key: value` line'),
        ('two expected fences', _case(_swap('charts: all\n```', 'charts: all\n```\n```expected\ngear: none\n```')),
         'found 2'),
        ('files: all', _case(_swap('files: tools/x.py, docs/*.md', 'files: all')), '`files: all` is not allowed'),
        ('pages with a bad name', _case(_swap('charts: all', 'charts: all\npages: calc view')), 'not a page view name'),
        ('pages none mixed', _case(_swap('charts: all', 'charts: all\npages: none, calc/*')), 'stand alone'),
        ('level 0', _case(_swap('arms-warrior\n', 'arms-warrior 0\n')), 'outside levels 1-60'),
        ('Decisions heading with other words',
         _case(_swap('## Decisions (grilling, 2026-12-08)', '## Decisions still open')), 'has no `## Decisions` section'),
        ('Grilled not a real date', _case(_swap('Grilled: 2026-12-08', 'Grilled: 2026-13-45')),
         'does not start with a date'),
        ('wontfix ticket still in PRIORITY',
         _case(_swap('done (PR #1, merged 2026-12-01)', 'wontfix'), 'b/issues/04-done.md',
               lambda p: p + '| 3 | `b/issues/04-done.md` | x | wontfix | none |\n'), 'is wontfix but still has a row'),
        ('short PRIORITY row', _case(edit_priority=lambda p: p + '| see below |\n'), 'too few columns'),
        ('ready-for-human without Expected changes',
         _case(lambda t: t.replace('ready-for-agent', 'ready-for-human').replace('## Expected changes', '## Effect'),
               edit_priority=_swap('| ready-for-agent |', '| ready-for-human |')), 'no `## Expected changes` section'),
        ('fast lane with golden', _case(_fast(extra='golden: arms-warrior\n')), 'needs `golden: none`'),
        ('fast lane with pages', _case(_fast(extra='pages: calc/*\n')), 'needs `pages: none`'),
        ('fast lane file on the site', _case(_fast('site/gear/rank.js')), 'reaches the site or the addon'),
        ('fast lane file in the addon', _case(_fast('addon/**')), 'reaches the site or the addon'),
        ('fast lane glob that crosses into site', _case(_fast('**/*.md')), '(`site/**`)'),
        ('fast lane glob over a gate script', _case(_fast('tools/*.py')), 'reaches a guard rail (`tools/verify.py`)'),
        ('fast lane workflow file', _case(_fast('.github/workflows/verify.yml')), '(`.github/**`)'),
        ('fast lane top-level md reaches CLAUDE.md', _case(_fast('*.md')), '(`CLAUDE.md`)'),
        ('fast lane golden folder', _case(_fast('tools/golden/notes.md')), '(`tools/golden/**`)'),
        ('fast lane skill file', _case(_fast('.claude/skills/x/SKILL.md')), '(`.claude/**`)'),
        ('lane not fast', _case(_swap('charts: all', 'charts: all\nlane: slow')), '`lane`: `slow` is not `fast`'),
        ('fast lane still needs Decisions',
         _case(lambda t: _fast()(t).replace('## Decisions (grilling, 2026-12-08)', '## Notes')),
         'has no `## Decisions` section'),
        ('heading inside a fence does not count',
         _case(_swap('## Expected changes\n', '## Effect\n\n````\n## Expected changes\n````\n')),
         'no `## Expected changes` section'),
    ]
    failed = 0
    errs = check(*_good(), statuses, specs)
    if errs:
        failed += 1
        print('FAIL good tickets gave errors:\n  ' + '\n  '.join(errs))
    block, errs = parse_expected(GOOD_READY, specs)
    want = {'files': ['tools/x.py', 'docs/*.md'], 'golden': [('beast-mastery-hunter', 40, 60), ('arms-warrior', 1, 60)],
            'charts': 'all', 'gear': [], 'pages': [], 'lane': None}
    if errs or block != want:
        failed += 1
        print(f'FAIL parse_expected gave {block} {errs}')
    block, errs = parse_expected(GOOD_READY.replace('charts: all', 'charts: all\npages: calc/*, charts/dps'), specs)
    if errs or block['pages'] != ['calc/*', 'charts/dps']:
        failed += 1
        print(f'FAIL parse_expected pages gave {block} {errs}')
    if parse_depends('b/02 (x; y, z), b/03; w') != ([('b', '02'), ('b', '03')], []):
        failed += 1
        print('FAIL parse_depends')
    # fast-lane tickets that pass: no Grilled line, files clear of the site, the addon and the guard rails
    fast_ok = ['tools/x.py, docs/*.md', 'README.md, GLOSSARY.md, docs/**', 'tools/sync.py, tools/golden_notes.md',
               'tools/data/items.json', 'docs/*.md, tools/*.mjs']
    for files in fast_ok:
        errs = check(*_case(_fast(files)), statuses, specs)
        if errs:
            failed += 1
            print(f'FAIL fast lane with files: {files}: expected a pass, got {errs}')
    errs = check(*_case(lambda t: _fast()(t).replace('Status: ready-for-agent\n',
                                                     'Status: ready-for-agent\nGrilled: 2026-12-09\n')),
                 statuses, specs)
    if errs:
        failed += 1
        print(f'FAIL fast lane with a Grilled line: expected a pass, got {errs}')
    for name, (tickets, priority), want in cases:
        errs = check(tickets, priority, statuses, specs)
        hits = [e for e in errs if want in e]
        if not hits:
            failed += 1
            print(f'FAIL {name}: no error containing "{want}"; got {errs}')
        elif len(errs) != 1:
            failed += 1
            print(f'FAIL {name}: expected one error, got {errs}')
    total = len(cases) + 5 + len(fast_ok)
    print(f'ticket_check self-test: {total - failed} of {total} passed')
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--self-test', action='store_true', help='check made-up tickets inside this script')
    args = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # ticket text echoed to a cp1252 console
    if args.self_test:
        return self_test()
    if not os.path.isdir(SCRATCH):
        print('ticket_check: no .scratch/ folder here (CI or a fresh clone); nothing to check.')
        return 0
    tickets, priority = read_scratch(SCRATCH)
    errors = check(tickets, priority, load_statuses(), load_spec_keys())
    for e in errors:
        print(e)
    print(f'ticket_check: {len(tickets)} tickets, {len(errors)} errors')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
