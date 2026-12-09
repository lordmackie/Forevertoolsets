"""Check the tickets in .scratch/ (git-ignored, so only on a clone that has them).

    py tools/ticket_check.py              # check every .scratch/<feature>/issues/*.md and .scratch/PRIORITY.md
    py tools/ticket_check.py --self-test  # run the checks on small made-up tickets; never reads .scratch/
    py tools/ticket_check.py --batch-block <folder>/<NN>   # print a batch ticket's combined ```expected fence

Rules (docs/agents/issue-tracker.md). Every failure is an error; there are no warnings.
- Every ticket: a `Status:` line whose first word is a value from docs/agents/triage-labels.md.
- Open tickets (not done or wontfix): a row in .scratch/PRIORITY.md whose Status column has the same value, and a
  `Depends on:` line that starts with `none` or a comma list of refs `<folder>/<NN>` naming real tickets. Text after
  a `;` or inside parentheses is free.
- done and wontfix tickets: no row in PRIORITY.md.
- ready-for-agent and ready-for-human tickets: a `Grilled:` date, a `## Decisions` section and a valid block under
  `## Expected changes` (a fence tagged `expected`, see parse_expected). A fast-lane ticket (`lane: fast` in the
  block) needs no `Grilled:` line; its block must pass the fast-lane test (lane_errors).
- Drafts (agent-review/20): a ticket drafted ahead of its grilling holds `## Draft decisions (<date>)` and
  `## Draft expected changes`. A ready-for-agent or ready-for-human ticket may hold no `## Draft ...` heading, and no
  open ticket may hold both a draft and a real section of the same kind (Decisions, Expected changes).
- Every PRIORITY.md row names a ticket file that exists, once.
- A batch ticket (agent-review/11): a `Batch:` line in the header listing 2 to MAX_BATCH member refs. An open batch
  needs no `Grilled:`, `## Decisions` or Expected changes block of its own and may not write one: its block is the
  union of its members' blocks (batch_block; `--batch-block <ref>` prints it for the pull request body). Members
  exist, are `ready-for-agent` and are no batch themselves; no member sits in two open batches; no member depends on
  another unless that one is done; and no two members share a spec key in `golden`, `charts` or `gear`, where none
  may be `all`.

With no .scratch/ folder (CI, a fresh clone) it says so and exits 0.
tools/verify.py imports read_expected to read a ticket's Expected changes block, so a `lane: fast` block that breaks
the fast-lane test fails there too, locally and in CI. For a batch ticket read_expected returns the members' union.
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
MAX_BATCH = 4                                      # members per batch (agent-review/11, decision 4)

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


DRAFT_KINDS = ('Decisions', 'Expected changes')


def draft_headings(text):
    """The `## Draft ...` headings outside code fences -> list of (heading, kind), kind being one of DRAFT_KINDS
    (matched without regard to case, with an optional ` (...)` after it) or None."""
    out, fence = [], None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r'`{3,}', s)
        if m and fence is None:
            fence = m.group(0)
        elif m and s == m.group(0) and len(s) >= len(fence):
            fence = None
        elif fence is None and line.startswith('## Draft'):
            head = line[3:].strip()
            rest = head[len('Draft'):].strip().lower()
            kind = next((k for k in DRAFT_KINDS if rest == k.lower() or rest.startswith(k.lower() + ' (')), None)
            out.append((head, kind))
    return out


def draft_errors(text, label):
    """Errors for a ticket's draft sections (agent-review/20, decision 2)."""
    errors = []
    drafts = draft_headings(text)
    if label in READY:
        for head, _ in drafts:
            errors.append(f'is {label} but still has a draft heading `## {head}`; rename it at grilling')
        return errors                                   # a draft beside a real section is already caught above
    for kind in DRAFT_KINDS:
        if any(k == kind for _, k in drafts) and section(text, kind) is not None:
            errors.append(f'has both a `## Draft {kind.lower()}` and a `## {kind}` section; keep one')
    return errors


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


def parse_batch(value):
    """`Batch:` -> (refs, errors): a comma list of member refs `<folder>/<NN>`; text in parentheses is free."""
    refs, errors = [], []
    items = [p.strip() for p in strip_parens(value).split(',')]
    for item in items:
        m = REF.match(item)
        if m:
            refs.append((m.group(1), m.group(2)))
        else:
            errors.append(f'`{item}` is not a ref like `class-tuning-dec-2026/04`')
    return refs, errors


def has_fence(text):
    """Does the text hold an ```expected fence anywhere?"""
    return any(l.strip() == '```expected' for l in text.splitlines())


def union_blocks(blocks):
    """The union of parsed Expected changes blocks: lists joined in order without repeats, `all` wins, and the
    lane is fast only if every block is."""
    out = {k: [] for k in KEYS}
    out['lane'] = 'fast' if blocks and all(b.get('lane') == 'fast' for b in blocks) else None
    for k in KEYS:
        if k == 'lane':
            continue
        for b in blocks:
            if out[k] == 'all' or b[k] == 'all':
                out[k] = 'all'
                continue
            out[k] += [x for x in b[k] if x not in out[k]]
    return out


def render_block(block):
    """A parsed block as the text of an ```expected fence (parse_expected reads it back to the same block)."""
    def spec(t):
        s, lo, hi = t
        return s if (lo, hi) == (1, MAX_LEVEL) else (f'{s} {lo}' if lo == hi else f'{s} {lo}-{hi}')
    lines = ['```expected']
    for k in KEYS:
        if k == 'lane':
            if block['lane']:
                lines.append('lane: fast')
            continue
        v = block[k]
        v = 'all' if v == 'all' else (', '.join(spec(x) if k in SPEC_KEYS else x for x in v) or 'none')
        lines.append(f'{k}: {v}')
    return '\n'.join(lines + ['```'])


def member_path(scratch, folder, nn):
    hits = glob.glob(os.path.join(scratch, folder, 'issues', f'{nn}-*.md'))
    return hits[0] if len(hits) == 1 else None


def batch_block(path, spec_keys):
    """A batch ticket's block: the union of its members' blocks. Raises ValueError on a bad member."""
    scratch = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))
    text = open(path, encoding='utf-8').read()
    refs, errors = parse_batch(field(text, 'Batch') or '')
    if errors or not refs:
        raise ValueError(f'{path}: Batch: ' + ('; '.join(errors) or 'no members'))
    blocks = []
    for folder, nn in refs:
        mp = member_path(scratch, folder, nn)
        if not mp:
            raise ValueError(f'{path}: Batch: `{folder}/{nn}` names no ticket')
        mt = open(mp, encoding='utf-8').read()
        if field(mt, 'Batch') is not None:
            raise ValueError(f'{path}: Batch: `{folder}/{nn}` is itself a batch')
        b, errs = parse_expected(mt, spec_keys)
        if errs:
            raise ValueError(f'{mp}: ' + '; '.join(errs))
        blocks.append(b)
    block = union_blocks(blocks)
    errs = lane_errors(block)
    if errs:
        raise ValueError(f'{path}: ' + '; '.join(errs))
    return block


def batch_member_paths(path):
    """[(ref, path)] of a batch ticket's members; [] for a ticket that is no batch."""
    text = open(path, encoding='utf-8').read()
    value = field(text, 'Batch')
    if value is None:
        return []
    scratch = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))
    refs, _ = parse_batch(value)
    return [(f'{f}/{n}', member_path(scratch, f, n)) for f, n in refs]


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
    """A ticket file's Expected changes block (see parse_expected), or a batch ticket's union of its members' blocks
    (batch_block). Raises ValueError if it is missing or invalid."""
    with open(path, encoding='utf-8') as f:
        text = f.read()
    spec_keys = load_spec_keys() if spec_keys is None else spec_keys
    if field(text, 'Batch') is not None:
        return batch_block(path, spec_keys)
    block, errors = parse_expected(text, spec_keys)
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

    def find(folder, nn):
        hits = [p for p in tickets if p.startswith(f'{folder}/issues/{nn}-')]
        return hits[0] if len(hits) == 1 else None

    in_batch = {}                                               # member path -> the open batch it sits in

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

        for e in draft_errors(text, label):
            bad(e)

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

        batch = field(text, 'Batch')
        if batch is not None:
            errors.extend(f'{path}: {e}' for e in check_batch(path, batch, text, tickets, find, in_batch, spec_keys))
            continue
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


def check_batch(path, value, text, tickets, find, in_batch, spec_keys):
    """Errors for an open batch ticket (agent-review/11, decisions 1 to 4)."""
    errors = []
    refs, perr = parse_batch(value)
    errors += [f'Batch: {e}' for e in perr]
    if has_fence(text):
        errors.append('a batch writes no ```expected fence; its block is its members\' union '
                      '(py tools/ticket_check.py --batch-block <ref> prints it)')
    if len(set(refs)) != len(refs):
        errors.append('Batch: a member is listed twice')
    if not perr and not 2 <= len(refs) <= MAX_BATCH:
        errors.append(f'Batch: has {len(refs)} members; a batch has 2 to {MAX_BATCH}')
    members = []
    for folder, nn in refs:
        ref = f'{folder}/{nn}'
        mp = find(folder, nn)
        if not mp:
            errors.append(f'Batch: `{ref}` names no ticket')
            continue
        mt = tickets[mp]
        if field(mt, 'Batch') is not None:
            errors.append(f'Batch: `{ref}` is itself a batch')
            continue
        mlabel = ((field(mt, 'Status') or '').split() or [''])[0]
        if mlabel != 'ready-for-agent':
            errors.append(f'Batch: `{ref}` is `{mlabel}`, not ready-for-agent')
        if mp in in_batch and in_batch[mp] != path:
            errors.append(f'Batch: `{ref}` is already in the batch `{in_batch[mp]}`')
        in_batch.setdefault(mp, path)
        block, xerr = parse_expected(mt, spec_keys)
        if xerr:
            errors.append(f'Batch: `{ref}` has no valid Expected changes block')
            continue
        members.append((ref, mp, mt, block))
    paths = {mp: ref for ref, mp, _, _ in members}
    for ref, mp, mt, block in members:
        drefs, _ = parse_depends(field(mt, 'Depends on') or 'none')
        for f, n in drefs:
            dp = find(f, n)
            if dp in paths:
                errors.append(f'Batch: `{ref}` depends on `{paths[dp]}`, another member; a batch member\'s '
                              f'dependencies must be done first')
        for k in SPEC_KEYS:
            if block[k] == 'all':
                errors.append(f'Batch: `{ref}` has `{k}: all`; such a ticket stays on its own')
    for k in SPEC_KEYS:
        seen = {}
        for ref, _, _, block in members:
            if block[k] == 'all':
                continue
            for spec in dict.fromkeys(s for s, _, _ in block[k]):
                if spec in seen:
                    errors.append(f'Batch: `{seen[spec]}` and `{ref}` both move `{k}` for `{spec}`; '
                                  f'members must touch different specs')
                else:
                    seen[spec] = ref
    if not errors:
        errors += lane_errors(union_blocks([b for _, _, _, b in members]))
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


GOOD_MEMBER = """# 05: Member

Status: ready-for-agent
Grilled: 2026-12-09
Depends on: none

## Decisions (grilling, 2026-12-09)

1. Something.

## Expected changes

```expected
files: {files}
golden: {spec} 40-60
charts: {spec}
gear: none
pages: calc/{spec}/L60
```
"""
GOOD_BATCH = "# 07: Batch\n\nStatus: ready-for-agent\nBatch: b/05, b/06 (two specs)\nDepends on: none\n\n## Notes\n"


def _batch(edit_batch=None, edit5=None, edit6=None, extra=None):
    """The good tickets plus a batch b/07 of two members b/05 (hunter) and b/06 (arms), each edit applied."""
    tickets, priority = _good()
    m5 = GOOD_MEMBER.format(files='site/calc/py/model.py.txt, addon/x/Hunter.lua', spec='beast-mastery-hunter')
    m6 = GOOD_MEMBER.replace('# 05', '# 06').format(files='site/calc/py/model.py.txt, addon/x/Warrior.lua',
                                                     spec='arms-warrior')
    tickets.update({'b/issues/05-m.md': edit5(m5) if edit5 else m5, 'b/issues/06-m.md': edit6(m6) if edit6 else m6,
                    'b/issues/07-batch.md': edit_batch(GOOD_BATCH) if edit_batch else GOOD_BATCH})
    for p, t in (extra or {}).items():
        tickets[p] = t
    for p in tickets:
        if p.startswith('b/issues/0') and p[10] in '5678':
            label = field(tickets[p], 'Status').split()[0]
            if label not in CLOSED:
                priority += f'| x | `{p}` | x | {label} | none |\n'
    return tickets, priority


def _batch_self_test(statuses, specs):
    """Batch cases (agent-review/11): returns the number failed and the number run."""
    failed, run = 0, 0
    errs = check(*_batch(), statuses, specs)
    run += 1
    if errs:
        failed += 1
        print(f'FAIL good batch gave errors: {errs}')
    cases = [
        ('batch with one member', _batch(_swap('b/05, b/06', 'b/05')), 'has 1 members'),
        ('batch with five members', _batch(_swap('b/05, b/06', 'b/05, b/06, b/02, b/03, a/01')), 'has 5 members'),
        ('batch member twice', _batch(_swap('b/05, b/06', 'b/05, b/05')), 'listed twice'),
        ('batch member missing', _batch(_swap('b/06', 'b/09')), '`b/09` names no ticket'),
        ('batch member not ready', _batch(edit6=_swap('Status: ready-for-agent', 'Status: needs-triage')),
         '`b/06` is `needs-triage`'),
        ('batch with its own fence', _batch(lambda t: t + '\n## Expected changes\n\n```expected\ngolden: none\n```\n'),
         'writes no ```expected fence'),
        ('batch members share a spec', _batch(edit6=lambda t: t.replace('golden: arms-warrior 40-60',
                                                                         'golden: beast-mastery-hunter 20')),
         'both move `golden` for `beast-mastery-hunter`'),
        ('batch member with charts: all', _batch(edit6=_swap('charts: arms-warrior', 'charts: all')),
         'has `charts: all`'),
        ('batch member depends on another', _batch(edit6=_swap('Depends on: none', 'Depends on: b/05 (tank60)')),
         'depends on `b/05`'),
        ('batch member a batch itself', _batch(edit6=lambda t: t.replace('Depends on: none',
                                                                         'Batch: b/05, b/02\nDepends on: none')),
         'is itself a batch'),
        ('batch ref malformed', _batch(_swap('b/05, b/06', 'b/05, ticket six')), '`ticket six` is not a ref'),
        ('member in two batches', _batch(extra={'b/issues/08-batch.md': GOOD_BATCH.replace('# 07', '# 08')}),
         'already in the batch'),
    ]
    for name, (tickets, priority), want in cases:
        run += 1
        errs = check(tickets, priority, statuses, specs)
        if not any(want in e for e in errs):
            failed += 1
            print(f'FAIL {name}: no error containing "{want}"; got {errs}')
    # the union block, rendered and read back
    run += 1
    tickets, _ = _batch()
    blocks = [parse_expected(tickets[p], specs)[0] for p in ('b/issues/05-m.md', 'b/issues/06-m.md')]
    u = union_blocks(blocks)
    want = {'files': ['site/calc/py/model.py.txt', 'addon/x/Hunter.lua', 'addon/x/Warrior.lua'],
            'golden': [('beast-mastery-hunter', 40, 60), ('arms-warrior', 40, 60)],
            'charts': [('beast-mastery-hunter', 1, 60), ('arms-warrior', 1, 60)], 'gear': [],
            'pages': ['calc/beast-mastery-hunter/L60', 'calc/arms-warrior/L60'], 'lane': None}
    back, errs = parse_expected('## Expected changes\n\n' + render_block(u) + '\n', specs)
    if u != want or errs or back != u:
        failed += 1
        print(f'FAIL union block: {u} / read back {back} {errs}')
    run += 1
    if union_blocks([dict(want, pages='all'), want])['pages'] != 'all':
        failed += 1
        print('FAIL union: `all` should win')
    return failed, run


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
        ('ready with a draft heading left',
         _case(_swap('## Comments', '## Draft decisions (2026-12-07)\n\n1. Old.\n\n## Comments')),
         'still has a draft heading `## Draft decisions (2026-12-07)`'),
        ('open ticket with draft and real Decisions',
         _case(lambda t: t + '\n## Draft decisions (2026-12-09)\n\n1. X.\n\n## Decisions (grilling, 2026-12-09)\n',
               'b/issues/02-open.md'), 'has both a `## Draft decisions` and a `## Decisions` section'),
        ('open ticket with draft and real Expected changes',
         _case(lambda t: t + '\n## Draft expected changes\n\n```expected\ngolden: none\n```\n\n'
                             '## Expected changes\n\n```expected\ngolden: none\n```\n', 'b/issues/02-open.md'),
         'has both a `## Draft expected changes` and a `## Expected changes` section'),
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
    # a drafted, ungrilled ticket passes: a Drafted line, drafts only, an expected fence under the draft heading
    drafted = GOOD_OPEN.replace('Status: needs-triage\n', 'Status: needs-triage\nDrafted: 2026-12-09\n') + (
        '\n## Draft decisions (2026-12-09)\n\n1. X.\n\n## Draft expected changes\n\n```expected\ngolden: none\n```\n'
        '\n## Comments\n')
    errs = check(*_case(lambda t: drafted, 'b/issues/02-open.md'), statuses, specs)
    if errs:
        failed += 1
        print(f'FAIL drafted ticket: expected a pass, got {errs}')
    if section(drafted, 'Decisions') is not None or section(drafted, 'Expected changes') is not None:
        failed += 1
        print('FAIL a draft heading was read as the real section')
    errs = check(*_case(_swap('## Comments', '````\n## Draft decisions\n````\n\n## Comments')), statuses, specs)
    if errs:
        failed += 1
        print(f'FAIL draft heading inside a fence: expected a pass, got {errs}')
    total = len(cases) + 8 + len(fast_ok)
    bf, bn = _batch_self_test(statuses, specs)
    failed, total = failed + bf, total + bn
    print(f'ticket_check self-test: {total - failed} of {total} passed')
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--self-test', action='store_true', help='check made-up tickets inside this script')
    ap.add_argument('--batch-block', metavar='FOLDER/NN', help="print a batch ticket's combined ```expected fence")
    args = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # ticket text echoed to a cp1252 console
    if args.self_test:
        return self_test()
    if args.batch_block:
        m = REF.match(args.batch_block)
        path = m and member_path(SCRATCH, *m.groups())
        if not path or field(open(path, encoding='utf-8').read(), 'Batch') is None:
            print(f'ticket_check: `{args.batch_block}` is not a batch ticket under .scratch/')
            return 1
        try:
            print(render_block(batch_block(path, load_spec_keys())))
        except ValueError as e:
            print(f'ticket_check: {e}')
            return 1
        return 0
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
