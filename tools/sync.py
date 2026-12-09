"""Bring the clone up to date after a merge: fetch, fast-forward main, delete local branches that are done.

    py tools/sync.py              # fetch --prune, fast-forward main, delete merged local branches, print what it did
    py tools/sync.py --dry-run    # touch nothing (no fetch either): print what it would do from the last fetch

Run it at the start of every ticket and once the pull request shows merged (tickets agent-review/07 and 13).
Several threads share one clone, so it never switches branches and never makes a merge commit.

main:
  on another branch (or detached)  git fetch origin main:main      (fast-forward only; git refuses anything else)
  on main, no tracked changes      git merge --ff-only origin/main
  on main with tracked changes     not updated: says so
  A non-fast-forward is not updated either: it says so. Branch cleanup still runs.

Local branches. Kept, always: main, the current branch, a branch checked out in any worktree, a branch with an open
pull request, a branch with commits not in main. Deleted:
  merged    `git branch --merged main`: deleted with `git branch -d`. When its remote branch still exists it is kept
            unless `gh` shows no open pull request for it (an open pull request needs its remote branch, so a
            merged branch whose remote is gone, or that never had one, needs no gh call).
  squashed  remote branch gone, not merged by git's count, and `gh pr list --state merged --head <branch>` shows a
            merged pull request whose head is this branch's tip (or contains it). Only these are deleted with
            `git branch -D`: git cannot see a squash merge as merged. Unconfirmed ones, and all of them when gh is
            missing or fails, are listed and kept.
Remote branches are never deleted here: GitHub's "Automatically delete head branches" setting does that on merge.

Exit code 1 when the fetch failed or main could not be fast-forwarded (after the cleanup still ran), else 0.
tools/sync_check.py checks all of this on throwaway repositories; verify.py runs it as a gate.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAIN = 'main'


class Repo:
    def __init__(self, path, gh_cmd):
        self.path = path
        self.gh_cmd = gh_cmd

    def git(self, *args, check=True):
        r = subprocess.run(['git', *args], cwd=self.path, capture_output=True, encoding='utf-8', errors='replace')
        if check and r.returncode:
            raise SystemExit(f'sync: git {" ".join(args)} failed: {r.stderr.strip()}')
        return r

    def out(self, *args):
        return self.git(*args).stdout.strip()

    def gh(self, *args):
        """Parsed JSON from gh, or None when gh is missing or fails."""
        try:
            r = subprocess.run([*self.gh_cmd, *args], cwd=self.path, capture_output=True, encoding='utf-8',
                               errors='replace', timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if r.returncode:
            return None
        try:
            return json.loads(r.stdout or 'null')
        except ValueError:
            return None

    def sha(self, ref):
        r = self.git('rev-parse', '--verify', '--quiet', ref + '^{commit}', check=False)
        return r.stdout.strip() if r.returncode == 0 else None

    def is_ancestor(self, a, b):
        return self.git('merge-base', '--is-ancestor', a, b, check=False).returncode == 0

    def count(self, a, b):
        return int(self.out('rev-list', '--count', f'{a}..{b}'))


def current_branch(repo):
    r = repo.git('symbolic-ref', '--quiet', '--short', 'HEAD', check=False)
    return r.stdout.strip() or None


def worktree_branches(repo):
    out = repo.out('worktree', 'list', '--porcelain')
    return {line[len('branch refs/heads/'):] for line in out.splitlines() if line.startswith('branch refs/heads/')}


def local_branches(repo):
    """{name: (tip, upstream or '', gone)}"""
    fmt = '%(refname:short)%00%(objectname)%00%(upstream:short)%00%(upstream:track)'
    res = {}
    for line in repo.out('for-each-ref', '--format=' + fmt, 'refs/heads').splitlines():
        name, tip, up, track = line.split('\0')
        res[name] = (tip, up, '[gone]' in track)
    return res


def short(sha):
    return sha[:7] if sha else '?'


def update_main(repo, current, dry):
    """(ok, message)"""
    old = repo.sha(f'refs/heads/{MAIN}')
    new = repo.sha(f'refs/remotes/origin/{MAIN}')
    if not old:
        return True, f'{MAIN}: no local {MAIN} branch, nothing to fast-forward'
    if not new:
        return False, f'{MAIN}: no origin/{MAIN} to fast-forward to'
    if old == new:
        return True, f'{MAIN}: already up to date at {short(old)}'
    if repo.is_ancestor(new, old):
        return True, f'{MAIN}: {short(old)} is ahead of origin/{MAIN} ({repo.count(new, old)} local commits), not moved'
    if not repo.is_ancestor(old, new):
        return False, (f'{MAIN}: not updated: local {MAIN} ({short(old)}) and origin/{MAIN} ({short(new)}) have split; '
                       f'a fast-forward is not possible. Sort it out by hand.')
    n = repo.count(old, new)
    if current == MAIN:
        dirty = repo.out('status', '--porcelain', '--untracked-files=no')
        if dirty:
            return False, (f'{MAIN}: not updated: {MAIN} is checked out with uncommitted changes to tracked files. '
                           f'Commit or stash them, then run sync again.')
        if dry:
            return True, f'{MAIN}: would fast-forward {short(old)} -> {short(new)} ({n} commits)'
        r = repo.git('merge', '--ff-only', f'origin/{MAIN}', check=False)
    else:
        if dry:
            return True, f'{MAIN}: would fast-forward {short(old)} -> {short(new)} ({n} commits)'
        r = repo.git('fetch', 'origin', f'{MAIN}:{MAIN}', check=False)
    if r.returncode:
        return False, f'{MAIN}: not updated: {(r.stderr or r.stdout).strip()}'
    return True, f'{MAIN}: fast-forwarded {short(old)} -> {short(new)} ({n} commits)'


def squash_confirmed(repo, name, tip):
    """(True, why) when gh shows a merged pull request from this branch that holds its tip; (False, why) or None."""
    prs = repo.gh('pr', 'list', '--state', 'merged', '--head', name, '--json', 'number,headRefOid', '--limit', '20')
    if prs is None:
        return None
    for pr in prs:
        head = pr.get('headRefOid') or ''
        if head == tip or (repo.sha(head) and repo.is_ancestor(tip, head)):
            return True, f'pull request #{pr.get("number")} merged (squash or rebase)'
    if prs:
        return False, 'a merged pull request exists, but the branch has commits after it'
    return False, 'no merged pull request found for it'


def plan(repo, current):
    """[(name, action, why)] with action 'delete', 'force' (-D, squash-confirmed) or 'keep'."""
    branches = local_branches(repo)
    in_worktree = worktree_branches(repo)
    has_main = repo.sha(f'refs/heads/{MAIN}') is not None
    merged = set(repo.out('branch', '--merged', MAIN, '--format=%(refname:short)').splitlines()) if has_main else set()
    open_heads = None                                   # fetched once, only when a branch needs it
    gh_failed = False
    rows = []
    for name in sorted(branches):
        tip, up, gone = branches[name]
        live_remote = bool(up) and not gone
        if name == MAIN:
            continue
        if name == current:
            rows.append((name, 'keep', 'the current branch'))
            continue
        if name in in_worktree:
            rows.append((name, 'keep', 'checked out in another worktree'))
            continue
        if name in merged:
            if live_remote:
                if open_heads is None and not gh_failed:
                    prs = repo.gh('pr', 'list', '--state', 'open', '--json', 'headRefName', '--limit', '500')
                    if prs is None:
                        gh_failed = True
                    else:
                        open_heads = {p.get('headRefName') for p in prs}
                if gh_failed:
                    rows.append((name, 'keep', 'merged, but gh could not say whether it has an open pull request'))
                    continue
                if name in open_heads:
                    rows.append((name, 'keep', 'has an open pull request'))
                    continue
            rows.append((name, 'delete', f'merged into {MAIN}'))
            continue
        if gone:
            res = squash_confirmed(repo, name, tip)
            if res is None:
                rows.append((name, 'keep', 'remote branch gone, not merged by git; gh unavailable, so not confirmed'))
            elif res[0]:
                rows.append((name, 'force', f'remote branch gone, {res[1]}'))
            else:
                rows.append((name, 'keep', f'remote branch gone, not merged by git; {res[1]}'))
            continue
        rows.append((name, 'keep', f'has commits not in {MAIN}'))
    return rows


def delete(repo, name, force):
    """git branch -D for a squash-confirmed branch, else git branch -d checked against main.

    `git branch -d` checks a branch against its upstream, or against HEAD when it has none or the remote branch is
    gone. HEAD is often another ticket's branch in the shared clone, so a branch merged into main would be refused.
    Pointing the branch's upstream at local main first makes git's own check be "merged into main". If git still
    refuses, the old upstream setting is put back."""
    if force:
        return repo.git('branch', '-D', name, check=False)
    _, up, gone = local_branches(repo)[name]
    if up and not gone:
        return repo.git('branch', '-d', name, check=False)
    saved = {k: repo.git('config', '--get', f'branch.{name}.{k}', check=False).stdout.strip()
             for k in ('remote', 'merge')}
    repo.git('config', f'branch.{name}.remote', '.')
    repo.git('config', f'branch.{name}.merge', f'refs/heads/{MAIN}')
    r = repo.git('branch', '-d', name, check=False)
    if r.returncode:
        for k, v in saved.items():
            if v:
                repo.git('config', f'branch.{name}.{k}', v)
            else:
                repo.git('config', '--unset', f'branch.{name}.{k}', check=False)
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description='Fetch, fast-forward main and delete local branches that are done.')
    ap.add_argument('--dry-run', action='store_true', help='touch nothing (no fetch); print what it would do')
    ap.add_argument('-C', dest='path', default=ROOT, help='the repository (default: this one)')
    ap.add_argument('--gh', default='["gh"]', help='the gh command as a JSON list (for tools/sync_check.py)')
    a = ap.parse_args(argv)
    repo = Repo(os.path.abspath(a.path), json.loads(a.gh))
    ok = True
    if a.dry_run:
        print('sync: dry run, nothing changed (results use the last fetch)')
    else:
        r = repo.git('fetch', '--prune', 'origin', check=False)
        if r.returncode:
            ok = False
            print(f'sync: git fetch --prune failed: {r.stderr.strip()}')
    current = current_branch(repo)
    main_ok, msg = update_main(repo, current, a.dry_run)
    ok = ok and main_ok
    print(msg)

    removed, kept = [], []
    for name, action, why in plan(repo, current):
        if action == 'keep':
            kept.append((name, why))
            continue
        if a.dry_run:
            removed.append((name, why))
            continue
        r = delete(repo, name, action == 'force')
        if r.returncode:
            kept.append((name, f'git refused to delete it: {r.stderr.strip().splitlines()[0] if r.stderr.strip() else "?"}'))
        else:
            removed.append((name, why))
    print(('Would remove' if a.dry_run else 'Removed') + f' ({len(removed)}):' + ('' if removed else ' none'))
    for name, why in removed:
        print(f'  {name}  ({why})')
    print(f'Kept ({len(kept)}):' + ('' if kept else ' none'))
    for name, why in kept:
        print(f'  {name}  ({why})')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
