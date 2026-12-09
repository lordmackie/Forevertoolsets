---
name: forever-toolset-workflow
description: The review-and-publish flow for the WoW Forever Toolset — ticket, grilling, verify, agent review, pull request, then the owner's merge (which deploys the public site). Use this before committing, pushing, merging or publishing anything in this repo, when publishing to a claude.ai artifact, when editing the README, and whenever the user says "publish", "push", "merge" or "deploy".
---

# Forever Toolset: review and publishing

The modeling rules and the "if you change this, do that" list are in `CLAUDE.md`. This skill is the publishing procedure.

## The steps

The owner's goal (2026-12-08): "the only things that should require my input are grilling and the final merge."

1. Ticket: new work starts as a ticket in `.scratch/` (`docs/agents/issue-tracker.md`).
2. Grilling with the owner, before any work begins. A fast-lane ticket (`lane: fast` in its Expected changes) skips it: one that cannot touch `site/`, `addon/` or the guard rails and moves no golden case, chart, gear result or page. Post one line ("starting fast-lane ticket X: what it does") and go on; on such a ticket you may add files outside `site/`, `addon/` and the guard rails to `files:` yourself, with a dated Comments line. The test and the guard-rail list are in `docs/agents/issue-tracker.md`. Tickets may be drafted ahead (`## Draft decisions`, status stays `needs-triage`) and grilled together in one message; the rules are in the same file, "Drafting ahead of the grilling".
3. Implement on the ticket branch, after syncing the clone (below).
4. Verify (below).
5. Agent review (below).
6. Pull request: commit, push the ticket branch and open the pull request without asking, and say what will change on the live site. CI runs on it (below).
7. The owner merges, by pressing Merge on the pull request on GitHub; the button offers merge commits only (squash and rebase merging are off, 2026-12-09). The merge is the deploy, so never merge on your own. Run `gh pr merge` only when the owner asks for it in the chat; it keeps its Allow tap. Never use `--admin` or auto-merge.
8. After the merge, sync and close the ticket without being asked (below, "After the pull request opens").

The tool and Toolset artifacts are an optional spot check, only when the owner asks. Never offer one on a schedule. A spot check publishes the branch's site to the Toolset artifact only, unless the owner names a tool artifact. How to publish is in `references/artifacts.md`; read it only for a spot check.

## Sync the clone at the start of a ticket and after a merge

- Run `py tools/sync.py` before branching for a new ticket, and again once the pull request shows merged. It fetches with `--prune`, fast-forwards `main` without switching branches, and deletes local branches that are merged (or squash-merged, confirmed by `gh`). It prints what it removed, what it kept and why, and where `main` moved. `--dry-run` only prints.
- It never deletes `main`, the current branch, a branch checked out in a worktree, a branch with an open pull request, or one with commits not in `main`. If it says `main` was not updated, read why before branching.
- GitHub deletes the head branch when a pull request merges ("Automatically delete head branches" is on), so remote branches need no cleanup.

## Verify before every pull request

- A hook in `.claude/settings.json` runs `tools/verify.py` (full mode) before any `gh pr create`, and blocks the command if it fails, anything is uncommitted, or the body file fails its check (below). Never try to get around it with another spelling of the command.
- Commits and pushes are not gated: commit work in progress on the ticket branch as often as helps. Run `py tools/verify.py` when it helps; `--full` is required before `review.py`. Put commit messages in a file (`git commit -F`): a message that mentions opening a pull request trips the hook.
- Set the branch's ticket once: `py tools/verify.py --set-ticket <folder>/<NN>`.
- If verify reports something out of scope, fix it, or stop and ask the owner to widen the ticket's Expected changes. Never widen it yourself, except `files:` on a fast-lane ticket, as above.
- When the page snapshots ran, the report lists the views whose text changed, the screenshots that differ, and the combined-site checks. When the pull request changes page text or pixels, link the contact sheet (`.scratch/<folder>/reports/<NN>-pages/index.html`) in the message that says the checks passed.

## Batches

Ready tickets on different specs that rewrite the same generated files can share one branch, regen, promote and pull request, through a batch ticket with a `Batch:` line. Its block is the members' union, never written by hand. Commit each member's hand edits on its own, then the regen. The rules (who forms one, limits, a member that drops out, closing) are in `docs/agents/issue-tracker.md`.

## Agent review, after verify and before the pull request

- Once `py tools/verify.py --full` passes and everything is committed, run `py tools/review.py`. It starts fresh-context reviewers (the lenses come from the changed paths, never your choice) and a verifier, and writes `.scratch/<folder>/reports/<NN>-review.md`. Never pass the reviewers your reasoning, and never edit their agent files to change a result.
- Confirmed findings block the pull request (ticket agent-review/17). So does a failed or incomplete review (not signed in, a cost cap): re-run it once the cause is fixed; a failed run does not use up a review. `review.py` exits 1 and the `gh pr create` hook blocks, naming each reason. Unsettled findings never block.
- A confirmed finding that contradicts the ticket's Decisions, its Expected changes or CLAUDE.md: fix it and run `review.py` again on the fixed commit, without asking. One you judge intended (the change is what the ticket wants): stop and send the owner the finding with a choice, waive or fix.
- The same finding confirmed again after a fix aimed at it: stop and ask the owner at once (waive, or how to fix), without using another review. A new finding of the same kind is a new finding.
- Still confirmed after the third review: stop and ask the owner to waive it or to ask for a fourth review (`--owner-asked`). At most three reviews per ticket without the owner (agent-review/21).
- Only the owner waives: `py tools/review.py --waive F1 --reason "..."` or `--waive-failed --reason "..."`, which need the owner's tap. Never waive, and never edit a review report by hand. A waiver holds for that commit's report only.
- When you tell the owner the pull request's checks all passed, add one line: "Agent review: N unsettled, N confirmed, N waived", linking the review report, and list the unsettled findings.
- After the merge, `tools/close_ticket.py` fills the ticket's row in `.scratch/agent-review/review-log.md` and points the ticket's Comments line to it (below, "Closing the ticket"). Missed findings: "none named" unless the owner says otherwise. If the owner later says which findings were real or what was missed, update the row by hand.

## The pull request body

- Write the words file `.scratch/<folder>/reports/<NN>-pr-words.md`: the attribution lines your instructions give, then `## Summary` and `## What changes on the live site` ("No site change" is fine).
- Run `py tools/pr_body.py` (`--footer <file>` appends a file at the very end). It writes `.scratch/<folder>/reports/<NN>-pr-body.md`: your words, the ticket's ```` ```expected ```` fence (the combined block for a batch), the verify report with its `Reviewers:` line, and the review report's "Agent review" section, which lists waived and unsettled findings. GitHub has no `.scratch/`, so CI reads the block from the body.
- It refuses, naming why, when anything is uncommitted, when the verify or review report is not for the current commit, or when the review still blocks. Fix the cause and run it again.
- Pass the file: `gh pr create --title "..." --body-file <file>`. The hook blocks `--body` and a missing body file, and checks that the file's fence equals the ticket's block. After a new commit, run the script again and `gh pr edit <n> --body-file <file>` (the same fence check; CI reruns on the push).

## After the pull request opens

- **Checks watch.** Right after `gh pr create`, start one background `gh pr checks <n> --watch`, so the thread wakes when the checks end. Report a failed check right away.
- **Ready message.** Once every check is green, send one message: the pull request link, what changes on the live site (or "no site change"), and the review line (number of review rounds, any waivers, and the "Agent review:" line above). No ready message goes out until the checks are green.
- **Merge watch.** Then keep a background watch on the pull request until it is merged or closed: `gh pr view <n> --json state` about once a minute. The owner saying "merged" in the chat also works. If it is closed without being merged, tell the owner and leave the ticket open.
- **Closing the ticket.** Once it shows merged, without being asked: run `py tools/close_ticket.py <folder>/<NN> --pr <N>` (add `--real "..."` when the review had findings or more than one round, `--missed "..."` when the owner named something; `docs/regen.md`). It syncs, sets the status, takes the PRIORITY.md row out, fills the review-log row and the Comments line, and puts everything back if `ticket_check.py` then fails. Then send the owner a one-line note that it is done.

## CI and the rule on `main`

- `.github/workflows/verify.yml` runs `verify.py --ci` (full mode) on every pull request into `main`, on a Windows machine. It reruns when the body is edited. Its job summary shows the block it used, then the report; the report is also a run artifact. Trust that copy, not one pasted by the agent.
- A repository ruleset (`.github/rulesets/main.json`) requires a pull request and the green `verify` check, with the branch up to date with `main`, and blocks force pushes and deleting `main`. Nobody can bypass it, the owner included.
- In an emergency the owner turns the ruleset off in GitHub's Settings page, then back on. Never do that for them, and never use `gh pr merge --admin`.
- Every `gh api` call on rulesets or branch protection needs the owner's tap (the `ask` list in `.claude/settings.json`). Say what it will change before asking.

## Rules around the flow

- Ticket branches are pushed and pull requests opened without asking; `main` changes only when the owner merges a pull request. Pushing to the deploy branch (`main`, Vercel project `wow-gear-finder`, domain `forevertoolsets.vercel.app`) deploys the public site immediately. Merging a pull request into that branch also deploys.
- The merge is the deploy and is always the owner's. GitHub only allows it once the `verify` check is green.
- A new tool starts as a ticket and a folder under `site/`, like any change. The owner may still ask for an artifact of it.
- There is one public link only (forevertoolsets). The site's header and browser-tab title read "WoW Forever Toolset"; the private artifact names stay unchanged.

## README

- `README.md` explains the Toolset and how to use it, in plain short sentences for players.
- Keep it updated whenever the Toolset changes; a README change goes in with the ticket's pull request.
- It lives at the repo root only and must **never** appear on the site (never inside `site/`).

## Files on the owner's computer

- Pre-repo files, including the class spell and talent lists, are kept for reference in `E:\Claude\FTS Old`. Most are out of date.

## About the owner

- The owner plays WoW Forever with a Paladin focus (Protection and Holy for leveling).
