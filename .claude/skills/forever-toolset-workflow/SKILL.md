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
3. Commit and push to GitHub. Wait for the go-ahead first, and say what will change on the live site.

## Verify before every commit and pull request

- A hook in `.claude/settings.json` runs `tools/verify.py` before any `git commit` (quick mode) and `gh pr create` (full mode), and blocks the command if it fails. Never try to get around it with another spelling of the command.
- Set the branch's ticket once: `py tools/verify.py --set-ticket <folder>/<NN>`. Stage everything before committing: the hook blocks a commit while tracked files have unstaged changes.
- If verify reports something out of scope, fix it, or stop and ask the owner to widen the ticket's Expected changes. Never widen it yourself.
- Paste the report (`.scratch/<folder>/reports/<NN>-verify.md`) into the pull request body, with its `Reviewers:` line.

Rules around the steps:

- Never update a tool artifact and the Toolset in the same step.
- Exception: a change to how the tools interact inside the Toolset may skip the tool artifact and go straight to the Toolset, but only after presenting it to the owner and getting approval for the exception.
- New tools start as their own independent artifact, then get merged into the Toolset.
- **Nothing goes to GitHub or Vercel until the owner says so.** Pushing to the deploy branch (`main`, Vercel project `wow-gear-finder`, domain `forevertoolsets.vercel.app`) deploys the public site immediately. Merging a pull request into that branch also deploys.
- When step 3 goes through a branch and a pull request, merging it is the deploy and needs the same go-ahead.
- There is one public link only (forevertoolsets). The site's header and browser-tab title read "WoW Forever Toolset"; the private artifact names stay unchanged.

## Publishing with the claude-artifacts tools

- The working tree has CRLF line endings (git autocrlf). Publish LF copies made in a scratch folder.
- Run `list_files` on the artifact first and publish only changed files (compare sha256 of the LF copies). Remove files the site no longer has.
- The standalone Gear Finder artifact serves its icon sprite as `icons.jpg`; the site and the Toolset use `../calc/item-icons.jpg`. Swap that path in the Gear Finder artifact's copy of `index.html`.
- The Toolset's root `index.html` keeps the artifact's own title ("Toolset"). Leave it unless the shell page itself changed.

## Without artifacts

Make the change locally, let the owner review it (for example `python3 -m http.server -d site 8000`), and only commit and push when they give the go-ahead.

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
