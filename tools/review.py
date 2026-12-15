"""Agent review (ticket agent-review/06): fresh-context reviewers, then a verification pass. Since agent-review/17,
confirmed findings block the pull request.

    py tools/review.py                 # review the branch's current commit (after `py tools/verify.py --full` passed)
    py tools/review.py --owner-asked   # a fourth or later review of the same ticket, only when the owner asks for one
    py tools/review.py --waive F1 --reason "..."     # the owner waives a confirmed finding (needs the owner's tap)
    py tools/review.py --waive-failed --reason "..." # the owner waives a failed or incomplete review (owner's tap)
    py tools/review.py --self-test     # the script's own checks, on made-up findings; starts no reviewer

What it does, in order:
  1. Refuses to start unless the tree is committed and clean, and `verify.py --full` passed on this exact tree (its
     pass cache and its report). No reviewer can override a failed coded check.
  2. Picks the lenses from the changed paths with verify.py's REVIEWERS table (model: all three; pages: scope and
     modeling; anything else: scope). The implementing agent cannot pick a lighter set.
  3. Makes a throwaway git worktree of the commit in .review/ (git-ignored) and writes the inputs beside it: the
     ticket, the diff against the merge-base and the verify report. CLAUDE.md and the lens's rule files are read in
     the worktree. Nothing comes from the implementing thread: no PR text, no chat.
  4. Starts each lens as its own headless `claude -p` run, in parallel: read-only tools, its model, a cost cap and a
     JSON schema for the findings. The brief is the lens's agent file in .claude/agents/, taken from the merge-base
     when it is there, so a branch cannot soften its own reviewer. A lens whose model is at its usage limit runs once
     more on its `fallback` model, and the report and the review log say so (agent-review/25).
  5. Drops, mechanically, every finding without evidence or citing a file or line that does not exist, and merges
     duplicates (no voting).
  6. Starts the verifier (.claude/agents/review-verify.md) in the same worktree with a limited shell. It marks each
     finding confirmed, disproven (with its reason) or unsettled.
  7. Writes .scratch/<folder>/reports/<NN>-review.md and .json next to the verify report, updates the review log
     (.scratch/agent-review/review-log.md) and deletes the worktree.

Blocking (ticket agent-review/17): the report blocks the pull request while it has a confirmed finding that the owner
has not waived, from a lens not in SHADOW_LENSES, or while the review failed or a lens or the verifier was incomplete
or failed and the owner has not waived that. review.py then exits 1 and prints each reason; the `gh pr create` hook
(verify.py --hook) blocks with the same reasons. Unsettled findings never block. A review that fails (no Claude CLI,
not signed in, a cost cap hit) still writes its report, saying why, and does not count toward MAX_RUNS. Waivers
belong to the report they are written into: a new commit needs a new review, and a finding that comes back is waived
again.
"""
import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import verify  # noqa: E402  (git, branch, merge_base, ticket_ref, ticket_path, tree_key, cache_load, lenses, LENS_NAMES)

# lens id: its agent file, model and cost cap (decisions 4 and 5); the agent files' frontmatter must agree. Optional
# (agent-review/25): effort (else the CLI's default), and fallback, the model to use when `model` is at its usage limit.
LENSES = {
    'scope': dict(agent='review-scope', model='sonnet', budget=2.0, rules=()),
    'port': dict(agent='review-port', model='sonnet', budget=2.0,
                 rules=('.claude/skills/wow-forever-addon/references/lua-model-port.md',)),
    'modeling': dict(agent='review-modeling', model='fable', budget=5.0, effort='medium', fallback='opus',
                     rules=('.claude/rules/model.md', '.claude/skills/build-calculator/SKILL.md')),
}
VERIFIER = dict(agent='review-verify', model='opus', budget=3.0)
READ_TOOLS = 'Read,Grep,Glob'
VERIFIER_ALLOW = ['Read', 'Grep', 'Glob', 'Bash(py tools/*)', 'Bash(node tools/*)', 'Bash(lua *)', 'Bash(luajit *)',
                  'Bash(git diff)', 'Bash(git diff *)', 'Bash(git show *)', 'Bash(git log)', 'Bash(git log *)']
MAX_FINDINGS = 10
MAX_RUNS = 3                      # agent-review/21: one review, up to two more after fixes; more only when the owner asks
SHADOW_LENSES = ()                # agent-review/17 decision 1: lens ids that still run and report but never block
TIMEOUT = 40 * 60                 # seconds per claude run
WORK = os.path.join(ROOT, '.review')
REVIEW_LOG = os.path.join(ROOT, '.scratch', 'agent-review', 'review-log.md')
SEVERITIES = ('high', 'medium', 'low')
VERDICTS = ('confirmed', 'disproven', 'unsettled')

EVIDENCE = {'type': 'object', 'additionalProperties': False, 'properties': {
    'file': {'type': 'string', 'description': 'path, relative to the working folder (or an input file\'s full path)'},
    'line': {'type': 'integer', 'description': '1-based line number in that file'},
    'text': {'type': 'string', 'description': 'what that line says'},
    'command': {'type': 'string'}, 'output': {'type': 'string', 'description': 'the part of the output that shows it'}}}
FINDINGS_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['findings'], 'properties': {
    'findings': {'type': 'array', 'maxItems': MAX_FINDINGS, 'items': {
        'type': 'object', 'additionalProperties': False, 'required': ['claim', 'severity', 'evidence'], 'properties': {
            'claim': {'type': 'string'}, 'severity': {'enum': list(SEVERITIES)},
            'evidence': {'type': 'array', 'items': EVIDENCE}}}}}}
VERDICTS_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['verdicts'], 'properties': {
    'verdicts': {'type': 'array', 'items': {
        'type': 'object', 'additionalProperties': False, 'required': ['id', 'verdict', 'reason'], 'properties': {
            'id': {'type': 'string'}, 'verdict': {'enum': list(VERDICTS)}, 'reason': {'type': 'string'},
            'evidence': {'type': 'array', 'items': EVIDENCE}}}}}}


# ---------- the claude command line ----------
def claude_exe():
    """The CLI as a real executable: a .cmd or .bat shim would send the arguments through cmd.exe's quoting."""
    for c in (os.environ.get('REVIEW_CLAUDE'), shutil.which('claude.exe') or shutil.which('claude'),
              os.path.join(os.path.expanduser('~'), '.local', 'bin', 'claude.exe')):
        if c and os.path.isfile(c) and not c.lower().endswith(('.cmd', '.bat')):
            return c
    return None


def clean_env(extra_path=()):
    """The environment for a reviewer: none of the calling Claude session's variables (CLAUDE_CODE_SIMPLE would
    force an API key, and the session's own endpoint is not the reviewer's), with the tools' folders on PATH."""
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith('CLAUDE') and k != 'CLAUDE_CONFIG_DIR') and k != 'ANTHROPIC_BASE_URL'}
    env['CLAUDE_CODE_DISABLE_AUTO_MEMORY'] = '1'
    if extra_path:
        env['PATH'] = os.pathsep.join(list(extra_path) + [env.get('PATH', '')])
    return env


def agent_file(name, mb):
    """(frontmatter dict, body, where it came from) of .claude/agents/<name>.md: the merge-base's copy when it has one."""
    path = f'.claude/agents/{name}.md'
    raw, source = verify.show(mb, path), 'merge-base'
    if raw is None:
        raw, source = verify.read_now(path), 'this branch (not on main yet)'
    if raw is None:
        raise SystemExit(f'review: {path} is missing')
    return (*split_frontmatter(raw.decode('utf-8')), source)


def agent_notes(mb, head, show=None):
    """Report notes for the reviewers' agent files this branch changes (agent-review/18): one per changed file, the
    verifier's included. Compares the merge-base's copy with the reviewed commit's copy through git, never with the
    disk, whose copy carries CRLF on Windows and would differ every time."""
    show = show or verify.show
    notes = []
    for name in sorted({spec['agent'] for spec in LENSES.values()} | {VERIFIER['agent']}):
        path = f'.claude/agents/{name}.md'
        old, new = show(mb, path), show(head, path)
        if old is None and new is not None:
            notes.append(f'{name}.md is new on this branch, so a review that uses it takes its brief from the branch.')
        elif old is not None and old != new:
            notes.append(f'This branch changes {name}.md; the review used the merge-base\'s copy.')
    return notes


def split_frontmatter(text):
    text = text.replace('\r\n', '\n')
    m = re.match(r'---\n(.*?)\n---\n', text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).split('\n'):
        k, _, v = line.partition(':')
        meta[k.strip()] = v.strip()
    return meta, text[m.end():].strip()


def run_claude(argv, prompt, cwd, env):
    """{status: ok|incomplete|failed, reason, data, cost, seconds}. Never raises."""
    t = time.time()
    out = dict(status='failed', reason='', data=None, cost=0.0, seconds=0)
    try:
        r = subprocess.run(argv, input=prompt, cwd=cwd, env=env, capture_output=True, encoding='utf-8',
                           errors='replace', timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        out.update(reason=f'timed out after {TIMEOUT // 60} minutes', seconds=round(time.time() - t))
        return out
    except OSError as e:
        out.update(reason=f'could not start the Claude CLI: {e}')
        return out
    out['seconds'] = round(time.time() - t)
    out.update(parse_result(r.returncode, r.stdout, r.stderr))
    return out


def parse_result(code, stdout, stderr):
    """Read `claude -p --output-format json` output. A cost cap hit is "incomplete", never "no findings"."""
    try:
        res = json.loads((stdout or '').strip().splitlines()[-1])
    except (ValueError, IndexError):
        tail = ((stderr or '') + (stdout or '')).strip().splitlines()[-3:]
        text = ' '.join(' / '.join(tail).split()).replace('|', '/')[:300]
        return dict(status='failed', reason=f'exit {code}, no JSON result: {text or "no output"}')
    cost = float(res.get('total_cost_usd') or 0)
    flags = ' '.join(str(res.get(k) or '') for k in ('subtype', 'terminal_reason')).lower()   # never the answer text
    if (res.get('is_error') or code) and 'budget' in flags:
        return dict(status='incomplete', reason='stopped at its cost cap', cost=cost)
    if res.get('is_error') or code:
        text = ' '.join(str(res.get('result') or res.get('subtype') or f'exit {code}').split()).replace('|', '/')
        if re.search(r'not logged in|/login|authenticat|oauth|expired', text, re.I):
            text = f'not signed in ({text}); run `claude auth login` once in a terminal'
        return dict(status='failed', reason=text[:300], cost=cost)
    data = res.get('structured_output')
    if data is None:
        try:
            data = json.loads(res.get('result') or '')
        except ValueError:
            return dict(status='failed', reason='no structured output in the result', cost=cost)
    return dict(status='ok', reason='', data=data, cost=cost)


def usage_limit(r):
    """Does this failed run's error read as a usage limit? Tolerant (agent-review/25, decision 4): "limit" together with
    "usage" or "reset". A cost cap is "incomplete", not "failed", and a sign-in error is never a limit."""
    text = r['reason']
    return (r['status'] == 'failed' and not text.startswith('not signed in')
            and bool(re.search(r'limit', text, re.I)) and bool(re.search(r'usage|reset', text, re.I)))


def run_lens(spec, run):
    """(result, model that gave it, the first model's limit message or None). `run(spec)` is one claude run. A run
    stopped by its model's usage limit is run once more on spec['fallback'], with everything else the same; that
    second result stands, failed or not. Cost and seconds count both runs."""
    first = run(spec)
    if not spec.get('fallback') or not usage_limit(first):
        return first, spec['model'], None
    second = run(dict(spec, model=spec['fallback']))
    return (dict(second, cost=first['cost'] + second['cost'], seconds=first['seconds'] + second['seconds']),
            spec['fallback'], first['reason'])


def base_argv(exe, spec, meta, body, tools, schema, add_dirs, settings):
    argv = [exe, '-p', '--model', spec['model'], '--tools', tools, '--append-system-prompt', body,
            '--json-schema', json.dumps(schema), '--output-format', 'json', '--max-budget-usd', f'{spec["budget"]:g}',
            '--no-session-persistence', '--strict-mcp-config', '--disable-slash-commands',
            '--setting-sources', 'local', '--settings', json.dumps(settings), '--permission-mode', 'dontAsk']
    if spec.get('effort'):
        argv += ['--effort', spec['effort']]
    for d in add_dirs:
        argv += ['--add-dir', d]
    return argv


# ---------- findings: the mechanical checks ----------
def resolve(path, roots):
    """(display path, absolute path) for a cited file inside one of roots {label: folder}, else (path, None)."""
    p = (path or '').strip().strip('`').replace('\\', '/')
    m = re.match(r'^(.*?):(\d+)$', p)                    # `file.py:12` written into the file field
    if m:
        p = m.group(1)
    for label, root in roots.items():
        root_n = os.path.normcase(os.path.normpath(root))
        cand = os.path.normpath(p if os.path.isabs(p) else os.path.join(root, p))
        if os.path.normcase(cand).startswith(root_n + os.sep) and os.path.isfile(cand):
            rel = os.path.relpath(cand, root).replace(os.sep, '/')
            return (rel if not label else f'{label}/{rel}'), cand
    return p, None


def line_count(path, cache):
    if path not in cache:
        with open(path, 'rb') as f:
            cache[path] = len(f.read().splitlines())
    return cache[path]


def check_evidence(items, roots, cache):
    """(clean evidence list, reason it fails or None). Every cited file and line must exist."""
    clean = []
    for e in items or []:
        if not isinstance(e, dict):
            continue
        if e.get('file'):
            shown, real = resolve(e['file'], roots)
            if not real:
                return clean, f'cites {shown}, which does not exist'
            line = e.get('line')
            if line is None:
                return clean, f'cites {shown} without a line'
            if not isinstance(line, int) or not 1 <= line <= line_count(real, cache):
                return clean, f'cites {shown} line {line}, which does not exist'
            clean.append({k: v for k, v in dict(file=shown, line=line, text=e.get('text')).items() if v is not None})
        elif (e.get('command') or '').strip() and (e.get('output') or '').strip():
            clean.append(dict(command=e['command'].strip(), output=e['output'].strip()[:2000]))
    return clean, None if clean else 'no evidence'


def screen(lens, findings, roots):
    """(kept, dropped) for one lens's findings."""
    kept, dropped, cache = [], [], {}
    for f in (findings or [])[:MAX_FINDINGS]:
        ev, why = check_evidence(f.get('evidence'), roots, cache)
        item = dict(lens=lens, claim=str(f.get('claim') or '').strip(),
                    severity=f.get('severity') if f.get('severity') in SEVERITIES else 'medium', evidence=ev)
        if not item['claim']:
            why = 'no claim'
        (dropped if why else kept).append(dict(item, dropped=why) if why else item)
    return kept, dropped


def dedupe(findings):
    """Merge findings that cite the same line of code (not of a Markdown rule file, which many findings quote), or
    make the same claim. No voting: merged, not counted. Nothing is lost: a merged finding keeps every other claim
    (`also`, shown to the verifier and the owner) and the union of the evidence."""
    out, seen = [], {}
    for f in findings:
        norm = re.sub(r'\W+', ' ', f['claim'].lower()).strip()
        keys = [('claim', norm)]
        keys += [('at', e['file'], e['line']) for e in f['evidence']
                 if 'line' in e and not e['file'].lower().endswith('.md') and not e['file'].startswith('input/')]
        hit = next((seen[k] for k in keys if k in seen), None)
        if hit is not None:
            if f['lens'] not in hit['lenses']:
                hit['lenses'].append(f['lens'])
            if SEVERITIES.index(f['severity']) < SEVERITIES.index(hit['severity']):
                hit['severity'] = f['severity']
            if norm != re.sub(r'\W+', ' ', hit['claim'].lower()).strip():
                hit['also'].append(f'{f["lens"]}: {f["claim"]}')
            hit['evidence'] += [e for e in f['evidence'] if e not in hit['evidence']]
            for k in keys:
                seen.setdefault(k, hit)
            continue
        g = dict(f, lenses=[f['lens']], also=[], evidence=list(f['evidence']))
        del g['lens']
        out.append(g)
        for k in keys:
            seen[k] = g
    for i, f in enumerate(out, 1):
        f['id'] = f'F{i}'
    return out


def apply_verdicts(findings, verdict_data, verifier_reason=None):
    """Each finding gets verdict, reason and the verifier's evidence. A finding without a verdict is unsettled."""
    by_id = {}
    for v in (verdict_data or {}).get('verdicts') or []:
        if isinstance(v, dict) and v.get('id') and v.get('verdict') in VERDICTS:
            by_id.setdefault(v['id'], v)
    for f in findings:
        v = by_id.get(f['id'])
        if v:
            f.update(verdict=v['verdict'], reason=str(v.get('reason') or '').strip(),
                     verifier_evidence=[e for e in v.get('evidence') or [] if isinstance(e, dict)])
        else:
            f.update(verdict='unsettled', reason=verifier_reason or 'the verifier gave no verdict for it',
                     verifier_evidence=[])
    return findings


# ---------- the report ----------
def fmt_evidence(e):
    if 'file' in e:
        at = f'`{e["file"]}' + (f':{e["line"]}`' if 'line' in e else '`')
        return at + (f': `{e["text"].strip()[:200]}`' if e.get('text') else '')
    out = e.get('output', '').strip().splitlines()
    return f'`{e["command"]}` gave `{(out[-1] if out else "")[:200]}`'


def waived(f):
    return f['verdict'] == 'confirmed' and bool(f.get('waiver'))


def counts(rep):
    """Findings by verdict; a waived confirmed finding counts as "waived", not "confirmed"."""
    c = {v: 0 for v in VERDICTS}
    c['waived'] = 0
    for f in rep['findings']:
        c['waived' if waived(f) else f['verdict']] += 1
    return c


def fell_back(r):
    """'Fable limit' for a run that fell back because of that model's usage limit, else ''."""
    return f'{r["limited"].capitalize()} limit' if r.get('limited') else ''


def headline(rep):
    fb = ''.join(f'; {verify.LENS_NAMES[r["lens"]]} ran on {r["model"].capitalize()}, {fell_back(r)} reached'
                 for r in rep['runs'] if fell_back(r))
    if rep['failed']:
        return f'review failed: {rep["failed"]}{fb}'
    c = counts(rep)
    s = f'{c["unsettled"]} unsettled, {c["confirmed"]} confirmed, {c["waived"]} waived, {c["disproven"]} disproven'
    bad = [f'{verify.LENS_NAMES.get(r["lens"], r["lens"])} {r["status"]}' for r in rep['runs'] if r['status'] != 'ok'
           and r['status'] != 'not needed']
    return s + (f' ({"; ".join(bad)})' if bad else '') + fb


def summary_line(rep):
    """The line for the owner's PR-ready message (decision 10)."""
    c = counts(rep)
    return f'Agent review: {c["unsettled"]} unsettled, {c["confirmed"]} confirmed, {c["waived"]} waived'


# ---------- blocking (ticket agent-review/17) ----------
CLEAR_HELP = ('A confirmed finding clears with a fix and another review on the fixed commit (`py tools/review.py`); '
              f'up to {MAX_RUNS} reviews per ticket without the owner. A failed or incomplete review clears with a '
              're-run that completes. If the change is intended, if the same finding is confirmed again after a fix '
              f'aimed at it, or if review {MAX_RUNS} still confirms one, stop and ask the owner: only the owner waives '
              '(`py tools/review.py --waive F1 --reason "..."`, or `--waive-failed --reason "..."`).')


def run_problems(rep):
    """Why the review failed or is incomplete, one line each; [] for a complete review."""
    if rep.get('failed'):
        return [f'the review failed: {rep["failed"]}']
    out = []
    for r in rep.get('runs') or []:
        if r['status'] not in ('ok', 'not needed'):
            name = 'the verifier' if r['lens'] == 'verify' else verify.LENS_NAMES.get(r['lens'], r['lens'])
            out.append(f'{name} {r["status"]}' + (f': {r["reason"]}' if r.get('reason') else ''))
    return out


def shadow_only(f, shadow=None):
    """True when every lens that raised this finding is in SHADOW_LENSES (decision 1)."""
    shadow = SHADOW_LENSES if shadow is None else shadow
    return all(lens in shadow for lens in f.get('lenses') or [])


def blocks(rep, shadow=None):
    """Every reason this report blocks the pull request; [] when it does not (decisions 1, 2 and 4)."""
    out = []
    if not rep.get('failed_waiver'):
        out += [f'failed or incomplete: {p}' for p in run_problems(rep)]
    for f in rep.get('findings') or []:
        if f.get('verdict') == 'confirmed' and not f.get('waiver') and not shadow_only(f, shadow):
            out.append(f'confirmed {f["id"]} ({", ".join(f.get("lenses") or [])}): {f["claim"]}')
    return out


def pr_section(rep, link):
    reasons = blocks(rep)
    L = ['## Agent review', '',
         f'{headline(rep)}. Lenses: {", ".join(verify.LENS_NAMES[i] for i in rep["lenses"])}. '
         f'Blocks the pull request: {"yes" if reasons else "no"}. Report: `{link}`.']
    con = [f for f in rep['findings'] if f['verdict'] == 'confirmed' and not waived(f)]
    if con:
        L += ['', 'Confirmed:', '']
        L += [f'- {f["id"]} ({", ".join(f["lenses"])}): {f["claim"]}'
              + (' (shadow lens only: does not block)' if shadow_only(f) else '') for f in con]
    wv = [f for f in rep['findings'] if waived(f)]
    if wv:
        L += ['', 'Waived by the owner:', '']
        L += [f'- {f["id"]} ({", ".join(f["lenses"])}): {f["claim"]} Reason: {f["waiver"]["reason"]} '
              f'({f["waiver"]["when"]})' for f in wv]
    if rep.get('failed_waiver') and run_problems(rep):
        w = rep['failed_waiver']
        L += ['', f'Failed or incomplete review, waived by the owner: {"; ".join(run_problems(rep))}. '
                  f'Reason: {w["reason"]} ({w["when"]})']
    uns = [f for f in rep['findings'] if f['verdict'] == 'unsettled']
    if uns:
        L += ['', 'Unsettled, for the owner:', '']
        L += [f'- {f["id"]} ({", ".join(f["lenses"])}): {f["claim"]}' for f in uns]
    return '\n'.join(L)


def render(rep, link):
    reasons = blocks(rep)
    L = [f'## Agent review: {rep["ticket"]}', '',
         f'- Result: **{headline(rep)}**',
         f'- Blocks the pull request: **{"yes" if reasons else "no"}**',
         f'- Commit: `{rep["commit"]}`, branch `{rep["branch"]}`, merge-base `{rep["merge_base"][:12]}`, {rep["when"]}',
         f'- Review {rep["run"]} of {MAX_RUNS} for this ticket'
         + (' (an extra review the owner asked for)' if rep['run'] > MAX_RUNS else ''),
         f'- Lenses (from the changed paths): {", ".join(verify.LENS_NAMES[i] for i in rep["lenses"])}'
         + (f'; in shadow (never block): {", ".join(SHADOW_LENSES)}' if SHADOW_LENSES else '')]
    L += [f'  - {r}' for r in reasons]
    if rep.get('failed_waiver') and run_problems(rep):
        w = rep['failed_waiver']
        L.append(f'- Failed or incomplete review waived by the owner, {w["when"]}: {w["reason"]}')
    L += ['', 'Confirmed findings block the pull request until a fix and another review clear them, or the owner '
              'waives them. Unsettled findings go to the owner and never block. After the merge, the agent marks '
              'which were real in the review log ("none named" missed unless the owner says otherwise).']
    for verdict, title in (('unsettled', 'Unsettled: for the owner'), ('confirmed', 'Confirmed by the verifier'),
                           ('disproven', 'Disproven by the verifier (dropped)')):
        fs = [f for f in rep['findings'] if f['verdict'] == verdict]
        L += ['', f'### {title}', '']
        if not fs:
            L.append('- none')
        for f in fs:
            L.append(f'- **{f["id"]}** ({f["severity"]}, {", ".join(verify.LENS_NAMES[i] for i in f["lenses"])}): '
                     f'{f["claim"]}')
            if f.get('waiver'):
                L.append(f'  - **waived by the owner**, {f["waiver"]["when"]}: {f["waiver"]["reason"]}')
            elif verdict == 'confirmed' and shadow_only(f):
                L.append('  - raised only by a lens in shadow: does not block')
            L += [f'  - also raised by {a}' for a in f.get('also') or []]
            L += [f'  - cited: {fmt_evidence(e)}' for e in f['evidence']]
            if f.get('reason'):
                L.append(f'  - verifier: {f["reason"]}')
            L += [f'  - verifier checked: {fmt_evidence(e)}' for e in f.get('verifier_evidence') or []
                  if 'file' in e or 'command' in e]
    L += ['', '### Dropped by the script (no evidence, or a cited file or line that does not exist)', '']
    L += [f'- {verify.LENS_NAMES[d["lens"]]}: {d["claim"] or "(no claim)"} ({d["dropped"]})' for d in rep['dropped']] or ['- none']
    L += ['', '### Runs', '', '| Run | Model | Status | Findings | Cost (USD) | Seconds | Brief from |', '|---|---|---|---|---|---|---|']
    for r in rep['runs']:
        name = 'Verifier' if r['lens'] == 'verify' else verify.LENS_NAMES[r['lens']]
        status = r['status'] + (f': {r["reason"]}' if r.get('reason') else '')
        model = r['model'] + (f' ({fell_back(r)} reached)' if fell_back(r) else '')
        L.append(f'| {name} | {model} | {status} | {r.get("findings", "")} | {r["cost"]:.2f} | {r["seconds"]} | '
                 f'{r.get("brief", "")} |')
    L.append(f'| Total | | | | {sum(r["cost"] for r in rep["runs"]):.2f} | | |')
    if rep.get('notes'):
        L += ['', '### Notes', ''] + [f'- {n}' for n in rep['notes']]
    L += ['', '### For the pull request body', '', '~~~markdown', pr_section(rep, link), '~~~', '']
    return '\n'.join(L)


def write_report(rep, ref):
    folder, nn = verify.ticket_check.REF.match(ref).groups()
    out = os.path.join(ROOT, '.scratch', folder, 'reports')
    os.makedirs(out, exist_ok=True)
    base = os.path.join(out, f'{nn}-review')
    link = os.path.relpath(base + '.md', ROOT).replace(os.sep, '/')
    json.dump(rep, open(base + '.json', 'w', encoding='utf-8', newline='\n'), indent=1)
    open(base + '.md', 'w', encoding='utf-8', newline='\n').write(render(rep, link))
    return link


LOG_HEAD = ['# Agent review: review log', '',
            'One row per reviewed ticket (tickets agent-review/06, decision 16, and agent-review/17, decision 8).',
            '`tools/review.py` fills the first columns. After the merge the agent fills "Real" (how many findings were',
            'real) and "Missed" (anything missed within the lenses: "none named" unless the owner says otherwise,',
            'agent-review/13), and updates them if the owner says more. Confirmed counts waived findings too. A lens that gives 2',
            'false confirmed findings goes back to shadow by a small ticket that adds it to SHADOW_LENSES in review.py.',
            'Rows from shadow mode (agent-review/06 to 08) have a tenth cell: the old Streak.', '',
            '| Ticket | Date | Commit | Lenses | Confirmed | Disproven | Unsettled | Real | Missed |',
            '|---|---|---|---|---|---|---|---|---|']


def log_row(rep):
    c = counts(rep)
    ran = {r['lens']: r['model'] + (f', {fell_back(r)}' if fell_back(r) else '') for r in rep['runs']}
    lenses = ', '.join(f'{i} ({ran[i]})' if i == 'modeling' and i in ran else i for i in rep['lenses'])
    lenses += (f' ({headline(rep)})' if run_problems(rep) else '')
    return (f'| {rep["ticket"]} | {rep["when"][:10]} | {rep["commit"][:7]} | {lenses} | {c["confirmed"] + c["waived"]} | '
            f'{c["disproven"]} | {c["unsettled"]} | ? | ? |')


def update_log(text, rep):
    """The review log with this ticket's row added, or replaced (a re-run keeps the Real and Missed columns)."""
    lines = (text or '').replace('\r\n', '\n').rstrip('\n').split('\n') if text else list(LOG_HEAD)
    row = log_row(rep)
    for i, l in enumerate(lines):
        cells = [c.strip() for c in l.strip().strip('|').split('|')]
        if l.startswith('|') and cells and cells[0] == rep['ticket']:
            old = cells + ['?'] * (9 - len(cells))
            new = [c.strip() for c in row.strip().strip('|').split('|')]
            lines[i] = '| ' + ' | '.join(new[:7] + old[7:]) + ' |'
            return '\n'.join(lines) + '\n'
    return '\n'.join(lines + [row]) + '\n'


# ---------- the run ----------
def prompt_for(lens, paths, changed, rules):
    job = verify.LENS_NAMES[lens]
    L = [f'Review this change as the {job} reviewer. Your working folder is a checkout of the branch\'s commit.', '',
         'Inputs (read them first):',
         f'- The ticket: {paths["ticket"]}',
         f'- The diff against the merge-base with main: {paths["diff"]}',
         f'- The verify.py report (every coded gate passed): {paths["verify"]}',
         '- CLAUDE.md (in the working folder)']
    L += [f'- {r} (in the working folder)' for r in rules]
    L += ['', f'Changed files ({len(changed)}): ' + ', '.join(changed), '',
          f'Answer with at most {MAX_FINDINGS} findings in the JSON schema. Every finding needs evidence: a file and '
          '1-based line (relative to the working folder, or an input file\'s full path above) with the text found '
          'there, or a command and its output. A finding without evidence, or citing a file or line that does not '
          'exist, is dropped. An empty list is a valid answer.']
    return '\n'.join(L)


def verifier_prompt(paths, lua=None):
    return '\n'.join([
        f'Lua 5.1 on this PC: run it as "{lua}" (with the quotes), for example "{lua}" tools/golden/run_golden.lua.'
        if lua else 'Lua was not found on this PC.',
        'Check each finding in the findings file against the branch\'s commit (your working folder).', '',
        f'- Findings (JSON; give one verdict per id): {paths["findings"]}',
        f'- The ticket: {paths["ticket"]}',
        f'- The diff against the merge-base with main: {paths["diff"]}',
        f'- The verify.py report: {paths["verify"]}',
        '- CLAUDE.md (in the working folder)', '',
        'Answer in the JSON schema: one verdict (confirmed, disproven or unsettled) for every finding id, each with a '
        'short reason and your own evidence (the file and line you read, or the command you ran and its output).'])


def run_allowed(history, owner_asked):
    """May another review start? Failed or incomplete runs (reviewed false) do not count (A17 decision 4)."""
    return owner_asked or sum(1 for h in history if h.get('reviewed')) < MAX_RUNS


def preflight(owner_asked):
    """(context dict) or SystemExit with the reason review.py will not start."""
    if sys.version_info[:2] < (3, 12):
        raise SystemExit(f'review: needs Python 3.12 or newer (this is {sys.version.split()[0]}); use `py`')
    b = verify.branch()
    ref = verify.ticket_ref(b)
    tpath = verify.ticket_path(ref) if ref else None
    if not tpath:
        raise SystemExit('review: no ticket set for this branch; set it with py tools/verify.py --set-ticket <folder>/<NN>')
    dirty = verify.git('status', '--porcelain', '-uall').strip()
    if dirty:
        raise SystemExit('review: commit first. The review reads the branch\'s commit, and these files differ from it:\n'
                         + dirty[:600])
    mb = verify.merge_base()
    if verify.tree_key('full', mb, ref, tpath) not in verify.cache_load():
        raise SystemExit('review: `py tools/verify.py --full` has not passed on this exact tree. Coded checks run '
                         'first; run it, then review.py again.')
    folder, nn = verify.ticket_check.REF.match(ref).groups()
    vpath = os.path.join(ROOT, '.scratch', folder, 'reports', f'{nn}-verify')
    head_tree = verify.git('rev-parse', 'HEAD^{tree}').strip()
    try:
        vrep = json.load(open(vpath + '.json', encoding='utf-8'))
    except (OSError, ValueError):
        vrep = {}
    if not (vrep.get('pass') and vrep.get('mode') == 'full' and vrep.get('tree') == head_tree
            and os.path.isfile(vpath + '.md')):
        raise SystemExit('review: the verify report on disk is not a full pass of this tree (a cached pass is not '
                         'rewritten). Run `py tools/verify.py --full --no-cache`, then review.py again.')
    prev = {}
    try:
        prev = json.load(open(verify.review_path(ref), encoding='utf-8'))
    except (OSError, ValueError):
        pass
    history = [h for h in prev.get('history', []) if prev.get('ticket') == ref]
    done = sum(1 for h in history if h.get('reviewed'))
    if not run_allowed(history, owner_asked):
        raise SystemExit(f'review: this ticket already had {done} reviews (at most {MAX_RUNS}: one, and up to '
                         f'{MAX_RUNS - 1} more after fixes). Run another only when the owner asks: '
                         f'py tools/review.py --owner-asked')
    return dict(branch=b, ref=ref, tpath=tpath, mb=mb, vmd=vpath + '.md', history=history, run=done + 1,
                head=verify.git('rev-parse', 'HEAD').strip())


def remove_work():
    tree = os.path.join(WORK, 'tree')
    if os.path.isdir(tree):
        subprocess.run(['git', 'worktree', 'remove', '--force', tree], cwd=ROOT, capture_output=True)
    shutil.rmtree(WORK, ignore_errors=True)
    subprocess.run(['git', 'worktree', 'prune'], cwd=ROOT, capture_output=True)


def write_ticket(tpath, out):
    """The reviewers' ticket.md: the ticket, and for a batch (agent-review/11, decision 7) every member ticket after
    it, each under its own `# Member ticket` heading, so each change is checked against its own member's Decisions."""
    text = open(tpath, encoding='utf-8').read()
    for ref, mp in verify.ticket_check.batch_member_paths(tpath):
        body = open(mp, encoding='utf-8').read() if mp else '(no such ticket file)\n'
        text += f'\n\n# Member ticket {ref}\n\n{body}'
    open(out, 'w', encoding='utf-8', newline='\n').write(text)


def review(owner_asked=False):
    ctx = preflight(owner_asked)
    changed = verify.changed_files(ctx['mb'])
    lens_ids = verify.lenses(changed)
    rep = dict(ticket=ctx['ref'], commit=ctx['head'], branch=ctx['branch'], merge_base=ctx['mb'],
               when=time.strftime('%Y-%m-%d %H:%M'), run=ctx['run'], lenses=lens_ids, changed=changed,
               findings=[], dropped=[], runs=[], notes=agent_notes(ctx['mb'], ctx['head']), failed=None)
    exe = claude_exe()
    remove_work()
    tree, inp = os.path.join(WORK, 'tree'), os.path.join(WORK, 'input')
    try:
        if not exe:
            rep['failed'] = 'the Claude CLI was not found (PATH or ~/.local/bin/claude.exe)'
            return finish(rep, ctx)
        g = subprocess.run(['git', 'worktree', 'add', '--detach', '--quiet', tree, ctx['head']], cwd=ROOT,
                           capture_output=True, text=True)
        if g.returncode:
            rep['failed'] = f'git worktree add failed: {g.stderr.strip()[:200]}'
            return finish(rep, ctx)
        os.makedirs(inp)
        paths = dict(ticket=os.path.join(inp, 'ticket.md'), diff=os.path.join(inp, 'diff.patch'),
                     verify=os.path.join(inp, 'verify-report.md'), findings=os.path.join(inp, 'findings.json'))
        write_ticket(ctx['tpath'], paths['ticket'])
        shutil.copyfile(ctx['vmd'], paths['verify'])
        diff = verify.git('diff', '--no-renames', '--stat', '--patch', ctx['mb'], ctx['head'], binary=True)
        open(paths['diff'], 'wb').write(diff)
        roots = {'': tree, 'input': inp}

        def one(lens):
            spec = LENSES[lens]
            meta, body, source = agent_file(spec['agent'], ctx['mb'])
            prompt = prompt_for(lens, paths, changed, spec['rules'])

            def run(sp):
                argv = base_argv(exe, sp, meta, body, READ_TOOLS, FINDINGS_SCHEMA, [inp], {'permissions': {
                    'allow': ['Read', 'Grep', 'Glob']}})
                return run_claude(argv, prompt, tree, clean_env())
            return (lens, spec, source, *run_lens(spec, run))

        with concurrent.futures.ThreadPoolExecutor(len(lens_ids)) as pool:
            results = list(pool.map(one, lens_ids))
        kept = []
        for lens, spec, source, r, model, limit in results:
            found = (r['data'] or {}).get('findings') if r['status'] == 'ok' else None
            k, d = screen(lens, found or [], roots)
            kept += k
            rep['dropped'] += d
            rep['runs'].append(dict(lens=lens, model=model, status=r['status'], reason=r['reason'],
                                    findings=len(found) if found is not None else '', cost=r['cost'],
                                    seconds=r['seconds'], brief=source))
            if limit:
                rep['runs'][-1]['limited'] = spec['model']
                rep['notes'].append(f'{verify.LENS_NAMES[lens]} ran on {model}: the {spec["model"]} run stopped at its '
                                    f'usage limit. Its message: {limit}')
        if all(r['status'] == 'failed' for _, _, _, r, _, _ in results):
            reasons = sorted({r['reason'] for _, _, _, r, _, _ in results})
            rep['failed'] = '; '.join(reasons)
        rep['findings'] = dedupe(kept)
        if rep['findings']:
            json.dump([{k: f[k] for k in ('id', 'lenses', 'claim', 'also', 'severity', 'evidence')} for f in rep['findings']],
                      open(paths['findings'], 'w', encoding='utf-8'), indent=1)
            meta, body, source = agent_file(VERIFIER['agent'], ctx['mb'])
            import regen
            allow, lua = list(VERIFIER_ALLOW), None
            try:                                # the reviewer's shell may not have Lua on PATH: allow its full path
                lua = regen.lua().replace('\\', '/')
                allow.append(f'Bash("{lua}" *)')
            except regen.GateFailed:
                pass
            argv = base_argv(exe, VERIFIER, meta, body, READ_TOOLS + ',Bash', VERDICTS_SCHEMA, [inp],
                             {'permissions': {'allow': allow}})
            r = run_claude(argv, verifier_prompt(paths, lua), tree, clean_env())
            rep['runs'].append(dict(lens='verify', model=VERIFIER['model'], status=r['status'], reason=r['reason'],
                                    findings=len((r['data'] or {}).get('verdicts') or []) if r['status'] == 'ok' else '',
                                    cost=r['cost'], seconds=r['seconds'], brief=source))
            apply_verdicts(rep['findings'], r['data'] if r['status'] == 'ok' else None,
                           None if r['status'] == 'ok' else f'the verifier {r["status"]}: {r["reason"]}')
        elif not rep['failed']:
            rep['runs'].append(dict(lens='verify', model=VERIFIER['model'], status='not needed',
                                    reason='no findings to check', findings='', cost=0.0, seconds=0, brief=''))
        return finish(rep, ctx)
    except (Exception, SystemExit) as e:        # a broken review still writes its report, which blocks (A17 dec. 4)
        rep['failed'] = f'review stopped: {type(e).__name__}: {" ".join(str(e).split()).replace("|", "/")[:300]}'
        for f in rep['findings']:
            if 'verdict' not in f:
                f.update(verdict='unsettled', reason='the review stopped before the verifier', verifier_evidence=[])
        return finish(rep, ctx)
    finally:
        remove_work()


def print_blocks(rep):
    """Print whether the report blocks the pull request, with each reason; 1 if it blocks, else 0."""
    reasons = blocks(rep)
    if not reasons:
        print('review: this report does not block the pull request')
        return 0
    print('review: this report blocks the pull request:')
    for r in reasons:
        print(f'  {r}')
    print(f'review: {CLEAR_HELP}')
    return 1


def finish(rep, ctx):
    reviewed = not run_problems(rep)            # A17 decision 4: a failed or incomplete run does not count toward MAX_RUNS
    rep['history'] = ctx['history'] + [dict(commit=rep['commit'], when=rep['when'], reviewed=reviewed)]
    link = write_report(rep, ctx['ref'])
    os.makedirs(os.path.dirname(REVIEW_LOG), exist_ok=True)
    old = open(REVIEW_LOG, encoding='utf-8').read() if os.path.isfile(REVIEW_LOG) else None
    open(REVIEW_LOG, 'w', encoding='utf-8', newline='\n').write(update_log(old, rep))
    print(f'review: {headline(rep)}. Report: {link}')
    print(f'review: {summary_line(rep)}')
    print(f'review: cost {sum(r["cost"] for r in rep["runs"]):.2f} USD; review log: '
          f'{os.path.relpath(REVIEW_LOG, ROOT).replace(os.sep, "/")}')
    return print_blocks(rep)                    # A17 decision 7: exit 1 while the report blocks


def waive(fid, reason):
    """The owner's waiver (A17 decisions 2 and 4): of confirmed finding `fid`, or of a failed or incomplete review
    when fid is None. Written into this commit's review JSON and Markdown report. On the settings `ask` list."""
    reason = ' '.join((reason or '').split())
    if not reason:
        raise SystemExit('review: a waiver needs --reason "..." (why the owner accepts it)')
    ref = verify.ticket_ref(verify.branch())
    if not ref or not verify.ticket_path(ref):
        raise SystemExit('review: no ticket set for this branch; set it with py tools/verify.py --set-ticket <folder>/<NN>')
    try:
        rep = json.load(open(verify.review_path(ref), encoding='utf-8'))
    except (OSError, ValueError):
        raise SystemExit('review: there is no review report for this ticket; run py tools/review.py first')
    head = verify.git('rev-parse', 'HEAD').strip()
    if rep.get('commit') != head:
        raise SystemExit(f'review: the review report is for commit {str(rep.get("commit"))[:12]}, not this commit '
                         f'({head[:12]}). Waivers do not carry over: review this commit first.')
    entry = dict(reason=reason, when=time.strftime('%Y-%m-%d %H:%M'))
    if fid is None:
        if not run_problems(rep):
            raise SystemExit('review: this review completed; there is no failed or incomplete review to waive')
        rep['failed_waiver'] = entry
        what = 'the failed or incomplete review'
    else:
        f = next((f for f in rep.get('findings') or [] if f.get('id') == fid.strip().upper()), None)
        if not f:
            raise SystemExit(f'review: the report has no finding {fid}')
        if f.get('verdict') != 'confirmed':
            raise SystemExit(f'review: {f["id"]} is {f.get("verdict")}; only confirmed findings block, so there is '
                             f'nothing to waive')
        f['waiver'] = entry
        what = f['id']
    link = write_report(rep, ref)
    print(f'review: waived {what}. Report: {link}')
    print(f'review: {summary_line(rep)}')
    print_blocks(rep)
    return 0


# ---------- self-test ----------
def self_test():
    import tempfile
    failed, checks = 0, 0

    def check(name, ok, got=''):
        nonlocal failed, checks
        checks += 1
        if not ok:
            failed += 1
            print(f'FAIL {name}: {got}')

    tmp = tempfile.mkdtemp(prefix='review-selftest-')
    try:
        os.makedirs(os.path.join(tmp, 'tree', 'site'))
        os.makedirs(os.path.join(tmp, 'input'))
        open(os.path.join(tmp, 'tree', 'site', 'a.py'), 'w').write('one\ntwo\nthree\n')
        open(os.path.join(tmp, 'input', 'ticket.md'), 'w').write('# t\n')
        open(os.path.join(tmp, 'outside.txt'), 'w').write('x\n')
        roots = {'': os.path.join(tmp, 'tree'), 'input': os.path.join(tmp, 'input')}
        fs = [dict(claim='good', severity='high', evidence=[dict(file='site/a.py', line=2, text='two')]),
              dict(claim='windows path', severity='low', evidence=[dict(file='site\\a.py:3', line=3)]),
              dict(claim='absolute input', severity='low',
                   evidence=[dict(file=os.path.join(tmp, 'input', 'ticket.md'), line=1)]),
              dict(claim='no evidence', severity='high', evidence=[]),
              dict(claim='missing file', severity='high', evidence=[dict(file='site/b.py', line=1)]),
              dict(claim='line past the end', severity='high', evidence=[dict(file='site/a.py', line=4)]),
              dict(claim='file without a line', severity='high', evidence=[dict(file='site/a.py')]),
              dict(claim='outside the tree', severity='high', evidence=[dict(file='../outside.txt', line=1)]),
              dict(claim='command', severity='medium', evidence=[dict(command='lua x.lua', output='12 differ')]),
              dict(claim='command without output', severity='medium', evidence=[dict(command='lua x.lua', output='')])]
        check('screen drops an empty claim', screen('scope', [dict(claim=' ', severity='high', evidence=[
            dict(file='site/a.py', line=1)])], roots)[1][0]['dropped'] == 'no claim')
        kept, dropped = screen('scope', fs, roots)
        check('screen keeps', [f['claim'] for f in kept] == ['good', 'windows path', 'absolute input', 'command'],
              [f['claim'] for f in kept])
        check('screen drops', [d['claim'] for d in dropped] == ['no evidence', 'missing file', 'line past the end',
                                                                'file without a line', 'outside the tree',
                                                                'command without output'],
              [(d['claim'], d['dropped']) for d in dropped])
        check('screen shows input files', kept[2]['evidence'][0]['file'] == 'input/ticket.md', kept[2]['evidence'])
        check('screen caps at 10', len(screen('scope', [fs[0]] * 14, roots)[0]) == MAX_FINDINGS)
        issues = os.path.join(tmp, '.scratch', 'b', 'issues')       # a batch: reviewers get every member ticket
        os.makedirs(issues)
        for nn in ('05', '06'):
            open(os.path.join(issues, f'{nn}-m.md'), 'w', encoding='utf-8').write(f'# {nn}: member\n\nStatus: x\n')
        open(os.path.join(issues, '07-b.md'), 'w', encoding='utf-8').write('# 07\n\nBatch: b/05, b/06\n')
        write_ticket(os.path.join(issues, '07-b.md'), os.path.join(tmp, 'batch.md'))
        t = open(os.path.join(tmp, 'batch.md'), encoding='utf-8').read()
        check('batch ticket carries its members', t.startswith('# 07') and '# Member ticket b/05\n\n# 05: member'
              in t and '# Member ticket b/06\n\n# 06: member' in t, t)
        write_ticket(os.path.join(issues, '05-m.md'), os.path.join(tmp, 'one.md'))
        check('plain ticket copied as is', open(os.path.join(tmp, 'one.md'), encoding='utf-8').read()
              == '# 05: member\n\nStatus: x\n')
        # agent-file notes (agent-review/18): git against git, so CRLF on disk gives no note
        repo = os.path.join(tmp, 'repo')
        os.makedirs(os.path.join(repo, '.claude', 'agents'))
        g = lambda *a: subprocess.run(['git', '-c', 'core.autocrlf=true', '-c', 'user.name=t', '-c', 'user.email=t@t',
                                       '-c', 'commit.gpgsign=false', *a], cwd=repo, capture_output=True, text=True)
        rshow = lambda rev, path: (lambda r: r.stdout if r.returncode == 0 else None)(
            subprocess.run(['git', 'show', f'{rev}:{path}'], cwd=repo, capture_output=True))
        agent = os.path.join(repo, '.claude', 'agents', 'review-scope.md')

        def commit(text):
            open(agent, 'w', encoding='utf-8', newline='').write(text)
            g('add', '-A')
            g('commit', '--allow-empty', '-q', '-m', 'x')
            return g('rev-parse', 'HEAD').stdout.strip()
        g('init', '-q')
        mb = commit('one\ntwo\n')
        crlf = commit('one\r\ntwo\r\n')
        edited = commit('one\r\nthree\r\n')
        check('agent notes: a CRLF-only difference gives no note', agent_notes(mb, crlf, rshow) == [],
              agent_notes(mb, crlf, rshow))
        got = agent_notes(mb, edited, rshow)
        check('agent notes: a real edit gives one note naming the file', len(got) == 1 and 'review-scope.md' in got[0],
              got)
    finally:                                    # git's object files are read-only on Windows
        shutil.rmtree(tmp, onexc=lambda fn, p, e: (os.chmod(p, 0o700), fn(p)))
    a = dict(lens='port', claim='Swapped operands in X', severity='medium', evidence=[dict(file='m.lua', line=4)])
    b = dict(lens='modeling', claim='other words', severity='high', evidence=[dict(file='m.lua', line=4)])
    c = dict(lens='scope', claim='swapped operands in x!', severity='low', evidence=[dict(command='c', output='o')])
    d = dict(lens='scope', claim='unrelated', severity='low', evidence=[dict(file='m.lua', line=5)])
    e = dict(lens='modeling', claim='same bug, cited second', severity='low',
             evidence=[dict(file='m.lua', line=3), dict(file='m.lua', line=5)])
    r1 = dict(lens='scope', claim='rule one', severity='low', evidence=[dict(file='CLAUDE.md', line=7), dict(file='x.py', line=1)])
    r2 = dict(lens='port', claim='rule two', severity='low', evidence=[dict(file='CLAUDE.md', line=7), dict(file='y.py', line=1)])
    merged = dedupe([a, b, c, d, e, r1, r2])
    check('dedupe merges by code line and claim, not by a shared rule line',
          [(f['id'], f['lenses'], f['severity']) for f in merged] ==
          [('F1', ['port', 'modeling', 'scope'], 'high'), ('F2', ['scope', 'modeling'], 'low'), ('F3', ['scope'], 'low'),
           ('F4', ['port'], 'low')], merged)
    check('dedupe keeps the other claims and the evidence', merged[0]['also'] == ['modeling: other words']
          and merged[1]['also'] == ['modeling: same bug, cited second'] and len(merged[1]['evidence']) == 2, merged)
    vs = apply_verdicts(dedupe([a, d]), {'verdicts': [dict(id='F1', verdict='confirmed', reason='seen'),
                                                     dict(id='F9', verdict='confirmed', reason='no such id')]})
    check('verdicts', [(f['verdict'], f['reason']) for f in vs] ==
          [('confirmed', 'seen'), ('unsettled', 'the verifier gave no verdict for it')], vs)
    vs = apply_verdicts(dedupe([a]), None, 'the verifier failed: x')
    check('verifier failure leaves unsettled', vs[0]['verdict'] == 'unsettled' and 'failed' in vs[0]['reason'], vs)
    # claude -p results
    ok = json.dumps(dict(type='result', subtype='success', is_error=False, total_cost_usd=0.4,
                         structured_output={'findings': []}))
    check('result ok', parse_result(0, ok, '') == dict(status='ok', reason='', data={'findings': []}, cost=0.4),
          parse_result(0, ok, ''))
    nolog = json.dumps(dict(type='result', subtype='success', is_error=True, total_cost_usd=0,
                            result='Not logged in · Please run /login'))
    r = parse_result(1, nolog, '')
    check('result not signed in', r['status'] == 'failed' and 'claude auth login' in r['reason'], r)
    cap = json.dumps(dict(type='result', subtype='error_max_budget_usd', is_error=True, total_cost_usd=2.01))
    check('result cost cap is incomplete', parse_result(1, cap, '')['status'] == 'incomplete', parse_result(1, cap, ''))
    check('result garbage', parse_result(1, 'oops', 'boom')['status'] == 'failed')
    said = json.dumps(dict(type='result', subtype='success', is_error=False, total_cost_usd=0.1,
                           result='the --max-budget-usd cap is fine', structured_output={'findings': []}))
    check('an answer that says budget is not a cost cap', parse_result(0, said, '')['status'] == 'ok')
    multi = json.dumps(dict(type='result', subtype='error_during_execution', is_error=True, result='a\nb | c'))
    check('reasons are one line without pipes', parse_result(1, multi, '')['reason'] == 'a b / c', parse_result(1, multi, ''))
    # a model at its usage limit (agent-review/25). These messages follow the texts in Claude Code 2.1.332, not a captured
    # run: pin the real one here the first time a report's Notes show it.
    err = lambda text: json.dumps(dict(type='result', subtype='success', is_error=True, total_cost_usd=0.1, result=text))
    limit = parse_result(1, err("You've hit your Fable limit · resets 3pm"), '')
    limits = [('limit and reset', limit, True),
              ('usage limit', parse_result(1, err('Claude AI USAGE LIMIT reached|1765800000'), ''), True),
              ('a limit without usage or reset', parse_result(1, err('Prompt is over the context limit'), ''), False),
              ('cost cap', parse_result(1, cap, ''), False), ('not signed in', parse_result(1, nolog, ''), False),
              ('sign-in error that names a usage limit',
               parse_result(1, err('OAuth token expired; usage limit unknown'), ''), False),
              ('other failure', parse_result(1, multi, ''), False), ('ok', parse_result(0, ok, ''), False)]
    for name, r, want in limits:
        check(f'usage limit: {name}', usage_limit(r) == want, r)
    good = dict(parse_result(0, ok, ''), seconds=5)

    def lens_run(lens, *results):
        left, models = [dict(dict(seconds=5), **r) for r in results], []

        def run(sp):
            models.append((sp['model'], sp.get('effort'), sp['budget']))
            return left.pop(0)
        return (*run_lens(LENSES[lens], run), models)
    r, model, msg, models = lens_run('modeling', limit, good)
    check('fallback: a usage limit runs the lens again on opus, same cap and effort', (r['status'], model, models)
          == ('ok', 'opus', [('fable', 'medium', 5.0), ('opus', 'medium', 5.0)]) and 'Fable limit' in msg, (model, models))
    check('fallback: cost and seconds count both runs', abs(r['cost'] - 0.5) < 1e-9 and r['seconds'] == 10, r)
    for name, first, _ in limits[2:]:
        got = lens_run('modeling', first)
        check(f'no fallback: {name}', got[1:] == ('fable', None, [('fable', 'medium', 5.0)]), got)
    got = lens_run('modeling', limit, parse_result(1, multi, ''))
    check("fallback: its own failure is reported as failed", got[0]['status'] == 'failed' and got[0]['reason'] == 'a b / c'
          and len(got[3]) == 2, got)
    check('fallback: only once', len(lens_run('modeling', limit, limit)[3]) == 2)
    check('no fallback for a lens without one', lens_run('scope', limit)[1:] == ('sonnet', None, [('sonnet', None, 2.0)]))
    argv = {k: base_argv('c', sp, {}, 'b', READ_TOOLS, {}, [], {}) for k, sp in [*LENSES.items(), ('verify', VERIFIER)]}
    check('effort: medium for modeling, the default for the rest', [k for k, a in argv.items() if '--effort' in a]
          == ['modeling'] and argv['modeling'][argv['modeling'].index('--effort') + 1] == 'medium', argv['modeling'])
    # lenses from the changed paths (decision 15)
    tiers = [(['site/calc/py/tables.json'], ['scope', 'port', 'modeling']), (['tools/stat_weights.py'], ['scope', 'port', 'modeling']),
             (['addon/ForeverToolset/Model/Engine.lua', 'README.md'], ['scope', 'port', 'modeling']),
             (['site/gear/rank.js'], ['scope', 'modeling']), (['tools/gear_rank.py'], ['scope', 'modeling']),
             (['site/charts/index.html'], ['scope', 'modeling']), (['README.md', 'site/calc/talents.json'], ['scope']),
             (['addon/ForeverToolset/Data/Ranking.lua'], ['scope'])]
    for paths, want in tiers:
        check(f'lenses {paths}', verify.lenses(paths) == want, verify.lenses(paths))
    # agent files agree with the table
    for lens, spec in list(LENSES.items()) + [('verify', VERIFIER)]:
        raw = verify.read_now(f'.claude/agents/{spec["agent"]}.md')
        meta, body = split_frontmatter(raw.decode('utf-8')) if raw else ({}, '')
        want_tools = READ_TOOLS + (',Bash' if lens == 'verify' else '')
        check(f'agent file {spec["agent"]}', meta.get('name') == spec['agent'] and meta.get('model') == spec['model']
              and meta.get('tools', '').replace(' ', '') == want_tools and len(body) > 200, meta)
    # report and review log
    rep = dict(ticket='x/01', commit='a' * 40, branch='b', merge_base='c' * 40, when='2026-12-08 20:00', run=1,
               lenses=['scope', 'port'], changed=[], findings=vs, dropped=[dict(lens='scope', claim='z', dropped='no evidence')],
               runs=[dict(lens='scope', model='sonnet', status='ok', reason='', findings=1, cost=0.5, seconds=9, brief='merge-base'),
                     dict(lens='port', model='sonnet', status='incomplete', reason='stopped at its cost cap', findings='',
                          cost=2.0, seconds=99, brief='merge-base')], notes=[], failed=None)
    md = render(rep, 'r.md')
    check('report order', md.index('### Unsettled') < md.index('### Confirmed') < md.index('### Disproven')
          < md.index('### Dropped') < md.index('### Runs'), md)
    check('report says incomplete', 'Python and Lua port incomplete' in md and '| Total | | | | 2.50' in md, md)
    check('report blocks on the incomplete lens, not on the unsettled finding',
          'Blocks the pull request: **yes**' in md and 'failed or incomplete: Python and Lua port incomplete' in md
          and 'confirmed F1' not in md and 'shadow' not in md.lower(), md)
    check('pr section', pr_section(rep, 'r.md').startswith('## Agent review\n') and 'Blocks the pull request: yes'
          in pr_section(rep, 'r.md'), pr_section(rep, 'r.md'))
    log = update_log(None, rep)
    check('log new', log.count('| x/01 |') == 1 and log.startswith('# Agent review: review log')
          and 'Streak |' not in log.split('\n| x/01')[0].splitlines()[-2], log)
    log = log.replace('| ? | ? |', '| 1 | none |')
    rep2 = dict(rep, findings=[], runs=rep['runs'][:1])
    log2 = update_log(log, rep2)
    check('log re-run keeps the Real and Missed columns', log2.count('| x/01 |') == 1 and '| 0 | 0 | 0 | 1 | none |' in log2, log2)
    old_row = '| x/03 | 2026-12-01 | abc1234 | scope | 0 | 0 | 0 | 0 | none | 3 |'
    check('log re-run of a shadow-mode row keeps its Streak cell',
          '| 0 | 0 | 0 | 0 | none | 3 |' in update_log(log2 + old_row + '\n', dict(rep2, ticket='x/03')))
    check('log appends other tickets', update_log(log2, dict(rep2, ticket='x/02')).count('\n| x/0') == 2)
    rep3 = dict(rep, failed='not signed in', findings=[], runs=[])
    check('failed review headline', headline(rep3) == 'review failed: not signed in', headline(rep3))
    mrun = dict(lens='modeling', model='fable', status='ok', reason='', findings=0, cost=1.0, seconds=9, brief='merge-base')
    rep4 = dict(rep, lenses=['scope', 'modeling'], findings=[], runs=[rep['runs'][0], mrun])
    check('log names the modeling model', '| scope, modeling (fable) |' in log_row(rep4), log_row(rep4))
    check('no fallback, no mark', 'limit' not in headline(rep4) and '| fable | ok |' in render(rep4, 'r.md'), headline(rep4))
    rep5 = dict(rep4, runs=[rep['runs'][0], dict(mrun, model='opus', limited='fable')])
    check('log marks the fallback', '| scope, modeling (opus, Fable limit) |' in log_row(rep5), log_row(rep5))
    check('report marks the fallback', '| Modeling rules and regressions | opus (Fable limit reached) | ok |'
          in render(rep5, 'r.md') and headline(rep5).endswith('; Modeling rules and regressions ran on Opus, Fable limit '
                                                              'reached'), headline(rep5))
    check('a completed fallback does not block', blocks(rep5) == [], blocks(rep5))
    # blocking (agent-review/17)
    con = lambda **k: dict(dict(id='F1', lenses=['scope'], claim='c', verdict='confirmed'), **k)
    okruns = [dict(lens='scope', status='ok'), dict(lens='verify', status='ok')]
    base = dict(failed=None, runs=okruns, findings=[])
    w = dict(reason='intended', when='2026-12-09 10:00')
    cases = [('clean', base, None, 0), ('confirmed', dict(base, findings=[con()]), None, 1),
             ('waived', dict(base, findings=[con(waiver=w)]), None, 0),
             ('shadow lens', dict(base, findings=[con()]), ('scope',), 0),
             ('merged with a blocking lens', dict(base, findings=[con(lenses=['scope', 'port'])]), ('scope',), 1),
             ('unsettled', dict(base, findings=[con(verdict='unsettled')]), None, 0),
             ('disproven', dict(base, findings=[con(verdict='disproven')]), None, 0),
             ('failed', dict(base, failed='not signed in', runs=[]), None, 1),
             ('failed and waived', dict(base, failed='not signed in', runs=[], failed_waiver=w), None, 0),
             ('verifier failed', dict(base, runs=[okruns[0], dict(lens='verify', status='failed', reason='x')]), None, 1),
             ('lens incomplete', dict(base, runs=[dict(lens='port', status='incomplete'), okruns[1]]), None, 1),
             ('waived failure keeps a confirmed finding',
              dict(base, findings=[con()], runs=[dict(lens='port', status='incomplete')], failed_waiver=w), None, 1),
             ('verifier not needed', dict(base, runs=[okruns[0], dict(lens='verify', status='not needed')]), None, 0)]
    for name, r, shadow, want in cases:
        got = blocks(r, shadow)
        check(f'blocks: {name}', len(got) == want, got)
    check('counts: waived apart from confirmed', counts(dict(findings=[con(), con(id='F2', waiver=w)]))
          == dict(confirmed=1, disproven=0, unsettled=0, waived=1))
    check('summary line', summary_line(dict(findings=[con(), con(id='F2', waiver=w), con(id='F3', verdict='unsettled')]))
          == 'Agent review: 1 unsettled, 1 confirmed, 1 waived')
    env = clean_env(['C:/lua'])
    check('clean env', not any(k.startswith('CLAUDE_CODE_S') or k == 'CLAUDECODE' for k in env)
          and env['PATH'].startswith('C:/lua'), [k for k in env if k.startswith('CLAUDE')])
    ok, bad = dict(reviewed=True), dict(reviewed=False)
    check('cap: two done allows a third', run_allowed([ok, ok], False))
    check('cap: three done refuses', not run_allowed([ok, ok, ok], False))
    check('cap: three done with --owner-asked allows', run_allowed([ok, ok, ok], True))
    check('cap: failed runs not counted', run_allowed([ok, bad, ok, bad], False))
    print(f'review self-test: {checks - failed} of {checks} passed')
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--owner-asked', action='store_true', help=f'allow a review past the {MAX_RUNS} per ticket')
    ap.add_argument('--self-test', action='store_true', help='check the script on made-up findings; starts no reviewer')
    ap.add_argument('--waive', metavar='ID', help='the owner waives this confirmed finding of the current report')
    ap.add_argument('--waive-failed', action='store_true', help='the owner waives a failed or incomplete review')
    ap.add_argument('--reason', help='why the owner waives it (with --waive or --waive-failed)')
    args = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, 'reconfigure'):
            s.reconfigure(encoding='utf-8', errors='replace')
    if args.self_test:
        return self_test()
    if args.waive and args.waive_failed:
        ap.error('give --waive or --waive-failed, not both')
    if args.waive or args.waive_failed:
        return waive(args.waive, args.reason)
    if args.reason:
        ap.error('--reason goes with --waive or --waive-failed')
    return review(args.owner_asked)


if __name__ == '__main__':
    sys.exit(main())
