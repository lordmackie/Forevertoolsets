---
name: forever-toolset-workflow
description: The gated review-and-publish steps for the WoW Forever Toolset — tool artifact, owner's review, Toolset artifact, owner's review, then GitHub (which deploys the public site). Use this before committing, pushing, merging or publishing anything in this repo, when publishing to a claude.ai artifact, when editing the README, and whenever the user says "publish", "push", "merge" or "deploy".
---

# Forever Toolset: review and publishing

The modeling rules and the "if you change this, do that" list are in `CLAUDE.md`. This skill is the publishing procedure.

## The steps (gated: wait for the go-ahead at every step)

The owner's rule, in their words: "We make a change → Push to the tools artifact → I check and review → Push to the toolset → I check and review → Push to github and vercel. Don't move to the next step until I give the go ahead."

1. Change one tool's private claude.ai artifact (Gear Finder, Build Calculator or DPS Charts). Wait for the owner's review.
2. Merge it into the **Toolset** artifact, which has one tab per tool and is the private version of the final website. Wait for the owner's review.
3. Commit, push the ticket branch and open the draft pull request without asking once verify passes, and say what will change on the live site. Never merge: the merge is the owner's.

## Sync the clone at the start of a ticket and after a merge

- Run `py tools/sync.py` before branching for a new ticket, and again once the owner says a pull request merged. It fetches with `--prune`, fast-forwards `main` without switching branches, and deletes local branches that are merged (or squash-merged, confirmed by `gh`). It prints what it removed, what it kept and why, and where `main` moved. `--dry-run` only prints.
- It never deletes `main`, the current branch, a branch checked out in a worktree, a branch with an open pull request, or one with commits not in `main`. If it says `main` was not updated, read why before branching.
- GitHub deletes the head branch when a pull request merges ("Automatically delete head branches" is on), so remote branches need no cleanup.

## Verify before every commit and pull request

- A hook in `.claude/settings.json` runs `tools/verify.py` before any `git commit` (quick mode) and `gh pr create` (full mode), and blocks the command if it fails. Never try to get around it with another spelling of the command.
- Set the branch's ticket once: `py tools/verify.py --set-ticket <folder>/<NN>`. Stage everything before committing: the hook blocks a commit while tracked files have unstaged changes.
- If verify reports something out of scope, fix it, or stop and ask the owner to widen the ticket's Expected changes. Never widen it yourself.
- Paste the report (`.scratch/<folder>/reports/<NN>-verify.md`) into the pull request body, with its `Reviewers:` line.
- When the page snapshots ran, the report lists the views whose text changed, the screenshots that differ, and the combined-site checks. Point the owner to the contact sheet (`.scratch/<folder>/reports/<NN>-pages/index.html`) at the steps 1 and 2 reviews. Steps 1 and 2 stay separate artifact reviews for now: after three tickets in a row where the owner's artifact review found nothing the report missed, a small follow-up ticket merges them into one look at changed views.
- Also copy the ticket's ```` ```expected ```` fence into the pull request body, unchanged. GitHub has no `.scratch/`, so CI reads the block from there.

## Agent review, after verify and before the pull request (shadow mode)

- Once `py tools/verify.py --full` passes and everything is committed, run `py tools/review.py`. It starts fresh-context reviewers (the lenses come from the changed paths, never your choice) and a verifier, and writes `.scratch/<folder>/reports/<NN>-review.md`. The `gh pr create` hook blocks until a report exists for the current commit. Never pass the reviewers your reasoning, and never edit their agent files to change a result.
- Copy the report's "Agent review (shadow)" section into the pull request body. If the review failed (not signed in, a cost cap), say so there and in your message to the owner; it does not block.
- Findings never block in shadow mode. If a confirmed finding is real and you fix it, run `review.py` once more on the fixed commit. At most two reviews per ticket; a third only when the owner asks (`--owner-asked`).
- When you tell the owner the pull request's checks all passed, add one line: "Agent review (shadow): N unsettled, N confirmed", linking the review report, and list the unsettled findings.
- After the owner says which findings were real and what was missed, fill in the ticket's row in `.scratch/agent-review/shadow-log.md` and point the ticket's Comments line to it.

## CI and the rule on `main`

- `.github/workflows/verify.yml` runs `verify.py --ci` (full mode) on every pull request into `main`, on a Windows machine. It reruns when the body is edited. Its job summary shows the block it used, then the report; the report is also a run artifact. Trust that copy, not one pasted by the agent.
- A repository ruleset (`.github/rulesets/main.json`) requires a pull request and the green `verify` check, with the branch up to date with `main`, and blocks force pushes and deleting `main`. Nobody can bypass it, the owner included.
- In an emergency the owner turns the ruleset off in GitHub's Settings page, then back on. Never do that for them, and never use `gh pr merge --admin`.
- Every `gh api` call on rulesets or branch protection needs the owner's tap (the `ask` list in `.claude/settings.json`). Say what it will change before asking.

Rules around the steps:

- Never update a tool artifact and the Toolset in the same step.
- Exception: a change to how the tools interact inside the Toolset may skip the tool artifact and go straight to the Toolset, but only after presenting it to the owner and getting approval for the exception.
- New tools start as their own independent artifact, then get merged into the Toolset.
- **Nothing goes to GitHub or Vercel until the owner says so.** Pushing to the deploy branch (`main`, Vercel project `wow-gear-finder`, domain `forevertoolsets.vercel.app`) deploys the public site immediately. Merging a pull request into that branch also deploys.
- When step 3 goes through a branch and a pull request, merging it is the deploy and needs the same go-ahead. GitHub only allows the merge once the `verify` check is green.
- There is one public link only (forevertoolsets). The site's header and browser-tab title read "WoW Forever Toolset"; the private artifact names stay unchanged.

## Publishing with the claude-artifacts tools

- The working tree has CRLF line endings (git autocrlf). Publish LF copies made in a scratch folder.
- Run `list_files` on the artifact first and publish only changed files (compare sha256 of the LF copies). Remove files the site no longer has.
- The standalone Gear Finder artifact serves its icon sprite as `icons.jpg`; the site and the Toolset use `../calc/item-icons.jpg`. Swap that path in the Gear Finder artifact's copy of `index.html`.
- The Toolset's root `index.html` keeps the artifact's own title ("Toolset"). Leave it unless the shell page itself changed.

## Without artifacts

Make the change locally, let the owner review it (for example `python3 -m http.server -d site 8000`), then commit, push the ticket branch and open the draft pull request without asking once verify passes. Never merge: the merge is the owner's.

## README

- `README.md` explains the Toolset and how to use it, in plain short sentences for players.
- Keep it updated whenever the Toolset changes, and upload the current README to GitHub with each publish.
- It lives at the repo root only and must **never** appear on the site (never inside `site/`).
- The owner also keeps a local copy on their computer (see below).

## Files on the owner's computer

- Everything for the Toolset lives in `E:\Claude\Forever Tool Set` (including the README copy). Any new file created on their computer goes there.
- That folder (and the claude.ai Project "Forever Tool Set") also holds spell and talent reference lists for every class, kept for building class builds.

## About the owner

- The owner plays WoW Forever with a Paladin focus (Protection and Holy for leveling).
