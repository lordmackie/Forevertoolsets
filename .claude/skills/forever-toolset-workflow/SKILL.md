---
name: forever-toolset-workflow
description: The owner's standing rules for working on the WoW Forever Toolset (Gear Finder, Build Calculator, DPS Charts) — the gated review-and-publish workflow, when pushing is allowed (it deploys the public site), README handling, where files go, and the modeling rules every tool follows. Use this before changing, committing or pushing anything in this repo, and whenever the user says "publish", "push", "merge", "deploy" or asks for a change to any tool.
---

# Forever Toolset: how the owner wants work done

## The publishing workflow (gated — wait for the go-ahead at every step)

The owner's rule, in their words: "We make a change → Push to the tools artifact → I check and review → Push to the toolset → I check and review → Push to github and vercel. Don't move to the next step until I give the go ahead."

- Each tool has its own private claude.ai artifact (Gear Finder, Build Calculator, DPS Charts). A **Toolset** artifact merges them, one tab per tool; it is the private version of the final website.
- Change one tool's artifact first. Never update a tool artifact and the Toolset in the same step.
- Exception: a change to how the tools interact inside the Toolset may skip the tool artifact and go straight to the Toolset — but only after presenting it to the owner and getting approval for the exception.
- New tools start as their own independent artifact, then get merged into the Toolset.
- **Nothing goes to GitHub or Vercel until the owner says so.** Pushing to the deploy branch (`ccr-44c35274-9177jx`, Vercel project `wow-gear-finder`, domain `forevertoolsets.vercel.app`) deploys the public site immediately. Merging a PR into that branch also deploys.
- In Claude Code with the claude-artifacts tools, follow the same steps: publish to each changed tool's artifact, wait for review, then the Toolset artifact, wait, then commit and push. Details that matter:
  - The working tree has CRLF line endings (git autocrlf); publish LF copies made in a scratch folder.
  - Run `list_files` on the artifact first and publish only changed files (compare sha256 of the LF copies); remove files the site no longer has.
  - The standalone Gear Finder artifact serves its icon sprite as `icons.jpg`; the site and the Toolset use `../calc/item-icons.jpg`. Swap that path in the Gear Finder artifact's copy of `index.html`.
  - The Toolset's root `index.html` keeps the artifact's own title ("Toolset"); leave it unless the shell page itself changed.
- Without artifacts: make the change locally, let the owner review it (e.g. `python3 -m http.server -d site 8000`), and only commit/push when they give the go-ahead.
- Either way, say what will change on the live site before pushing.
- There is one public link only (forevertoolsets). The site's header and browser-tab title read "WoW Forever Toolset"; the private artifact names stay unchanged.

## README

- `README.md` explains the Toolset and how to use it, in plain short sentences for players.
- Keep it updated whenever the Toolset changes, and upload the current README to GitHub with each publish.
- It lives at the repo root only and must **never** appear on the site (never inside `site/`).
- The owner also keeps a local copy on their computer (see below).

## Files on the owner's computer

- Everything for the Toolset lives in `E:\Claude\Forever Tool Set` (including the README copy). Any new file created on their computer goes there.
- That folder (and the claude.ai Project "Forever Tool Set") also holds spell and talent reference lists for every class, kept for building class builds.

## Modeling rules (all tools)

- Use WoW Forever's own numbers wherever they differ from Classic; where no difference can be found, assume Forever uses Classic's formulas until shown otherwise.
- **Source priority (owner's rule, Nov 23, 2026):** anything official from Blizzard (patch notes, hotfix notes, blue posts) takes absolute priority. Where Blizzard's notes give a number that conflicts with Wowhead, use the notes. Wowhead's WoW Forever data is the preferred third-party source and fills in everything the notes don't state; its Forever tooltips usually match the in-game ones.
- foreverchanges.pro collects the patch notes, but not every line on it is Blizzard's: lines marked "Found in the game", and client builds "Blizzard has posted no notes for", are the site's own datamining (third party). Only the lines it quotes from Blizzard's notes count as official.
- Stacking multipliers are additive unless the effect says otherwise.
- Only PvE matters: ignore PvP builds.

## Working with the owner

- When you strongly disagree with the owner's assertion or assumption, argue the case with evidence rather than just agreeing.
- The owner plays WoW Forever with a Paladin focus (Protection and Holy for leveling).
