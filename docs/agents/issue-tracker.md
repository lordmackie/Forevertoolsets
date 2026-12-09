# Issue tracker: local markdown

Issues and specs for this repo live as markdown files in `.scratch/`, which is git-ignored, so they stay off the public mirror.

## Conventions

- One feature per directory: `.scratch/<feature-slug>/`
- The spec is `.scratch/<feature-slug>/spec.md`
- Implementation issues are one file per ticket at `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01`, never a single combined tickets file
- Triage state is a `Status:` line near the top of each issue file (the allowed values are in `triage-labels.md`)
- Comments and conversation history append to the bottom of the file under a `## Comments` heading

## New work: ticket first, then grill

The tickets in `.scratch/` are the owner's todo list. Every new thing to address in the project goes through these steps, in order:

1. Write it as a ticket under the matching `.scratch/<feature-slug>/issues/`, or under a new feature folder, with `Status: needs-triage` and a `Depends on:` line (below). Slot it into `.scratch/PRIORITY.md` by that file's ordering rules, with its dependencies.
2. Grill the ticket with the owner using the `mattpocock-skills:grilling` skill. The step is done when the owner agrees with the plan. A ticket may be drafted ahead first, and drafted tickets may be grilled together in one message (below, "Drafting ahead of the grilling").
3. Record the outcome in the ticket: a `Grilled: <date>` line under `Status:`, a `## Decisions (grilling, <date>)` section and an `## Expected changes` block (below), drafted by the agent and agreed by the owner with the rest of the plan. Then set the `Status:` that the owner agreed (usually `ready-for-agent`).
4. Start the work. Only `ready-for-agent` and `ready-for-human` tickets are ready to work on. On the work's branch, tell verify which ticket it is, once: `py tools/verify.py --set-ticket <folder>/<NN>` (stored in the local git setting `branch.<name>.ticket`, never committed). Without it verify fails, so the pull request is blocked.

Anything found while grilling or working that falls outside the ticket becomes a new ticket and goes through the same steps.

## Drafting ahead of the grilling

Research never conflicts, so threads prepare tickets before their grilling, read-only (agent-review/20). Drafting runs ahead; grilling stays in priority order, and drafted tickets may be grilled together. Nothing starts without the owner's agreement: only the waiting moves out of the grilling.

- **What a draft is.** The thread gathers the facts (Blizzard's notes, Wowhead's Forever values, the model's current code), then writes into the ticket a `Drafted: <date>` line under `Status:`, a `## Draft decisions (<date>)` section and a `## Draft expected changes` section whose fence is still tagged `expected`. The status stays `needs-triage`. The draft decisions end with "Only the owner can answer": the real choices, and any in-game readings.
- **Which tickets.** Top down by `.scratch/PRIORITY.md`, skipping a ticket whose dependency is not grilled yet. At most 5 drafted, ungrilled tickets wait at once.
- **Who starts it.** The coordinator starts a drafting thread when fewer than 2 drafted tickets wait, posts one line in the project chat and goes on without waiting. The owner can ask for drafts any time.
- **Threads.** One thread may draft up to 4 tickets that share research (for example several tickets from one Blizzard post); otherwise one thread per ticket.
- **Staleness.** Just before the grilling message, the thread re-checks each draft against: a dependency merged since its `Drafted:` date, a Blizzard post newer than the patch-watch marker, and changes on `main` to the model code the draft cites. A stale draft is refreshed first and its `Drafted:` date updated.
- **One message grills several drafts.** The drafting thread grills its drafted tickets in one message, using the grilling skill: a block of numbered questions per ticket (T8-Q1, T9-Q1, ...), each worded so "yes" accepts the recommendation. "Yes to all" grills all of them; "yes except T9-Q2" settles the rest. A ticket the owner pushes back on goes on to normal further rounds alone. Every drafted grilling uses this layout: per ticket a heading, then each question as its own block, `❓ **T<n>-Q<m> - short title**: the question`, then the recommendation on a separate line starting `➡`, with `---` between questions.
- **At grilling.** The agreed drafts are renamed `## Decisions (grilling, <date>)` and `## Expected changes`, the `Drafted:` line is replaced by `Grilled: <date>`, and the agreed status is set (step 3).
- **In-game readings.** The coordinator collects the open readings from all drafts into one list, `.scratch/in-game-readings.md` (ticket, macro or tooltip, level and class), so one play session answers several tickets.

## The fast lane: tickets that cannot change the site

A ticket that cannot move a number or a page skips step 2 (agent-review/10). It is fast lane when its Expected changes block (below) says `lane: fast` and passes this test:

- `golden`, `charts`, `gear` and `pages` are all `none` (or left out);
- no `files:` glob reaches `site/` or `addon/`;
- no `files:` glob reaches a guard rail, the files that decide how agents are checked: `.claude/**` (settings, hooks, review agents, skills), `.github/**`, `CLAUDE.md`, `tools/verify.py`, `tools/review.py`, `tools/ticket_check.py`, `tools/regen.py`, `tools/golden/**` and `tools/data/regen_stamp.json`. The list lives once, as `GUARD_RAILS` in `tools/ticket_check.py`.

That leaves `README.md`, `GLOSSARY.md`, `docs/**` and the non-gate scripts in `tools/`. A glob reaches a path if it could match it: `tools/*.py` reaches `tools/verify.py`, and `*.md` reaches `CLAUDE.md`.

- **Marking it.** The agent adds `lane: fast` to the block, writes the `## Decisions` section itself and sets `Status: ready-for-agent`, with no `Grilled:` line. The owner can veto at any time ("grill it"): remove the key and grill the ticket.
- **Notice.** Before starting, post one line in the thread ("starting fast-lane ticket X: what it does") and go on without waiting. The owner's check is the pull request, where the block CI used sits at the top of the job summary.
- **Widening.** The agent may add files to `files:` itself if they are outside `site/`, `addon/` and the guard rails, with a dated line under `## Comments` saying what was added and why; the pull request body carries the widened block. Anything else (a site or addon file, a guard rail, any of the four keys) means stop and ask the owner, and the ticket leaves the fast lane and is grilled.
- **Everything else is unchanged.** Verify, the agent review (`tools/review.py`) and CI run as on any ticket. A fast-lane ticket gets a PRIORITY.md row and is placed by the normal ordering rules; it does not jump the queue for being quick. One the owner asks for directly in chat may go next.
- **Enforced.** `ticket_check.py` and `verify.py` (local and `--ci`) fail a `lane: fast` block that breaks the test. The normal scope check still fails any changed file outside `files:`.

## Batches: tickets that share a regen

Most model and item tickets end with a full regen that rewrites the same generated files, so they cannot run side by side. Tickets that are ready at the same time and touch different specs may instead be done as one batch: one branch, one regen, one golden promote, one pull request (agent-review/11).

- **The batch ticket.** A small ticket in the members' feature folder, for example `.scratch/class-tuning-dec-2026/issues/10-batch-dec-7.md`, with a `Status:` line, a `Batch:` line listing the members (`Batch: class-tuning-dec-2026/04, class-tuning-dec-2026/05`; text in parentheses is free), a `Depends on:` line and a PRIORITY.md row. It is not grilled: each member was. It has no `Grilled:` line, no Decisions and no ```` ```expected ```` fence of its own. The members keep their own rows; their Parallel column can say "batch with <ref>".
- **Its Expected changes** are the union of the members' blocks, built by the tools: `verify.py` and `review.py` use it, and `py tools/ticket_check.py --batch-block <folder>/<NN>` prints it. The verify report prints it too. `tools/pr_body.py` puts that union fence into the pull request body.
- **What may be batched** (`ticket_check.py` fails the rest): 2 to 4 members; each `ready-for-agent` and no batch itself; no member in two open batches; no member depending on another member (finish that one first); and no two members moving the same spec in `golden`, `charts` or `gear`, where none may be `all`. Not checked by code, so judged when the batch is formed: no two members change the same shared function (`tank60`, `survival()` and the like) or a shared rule (Stamina, base crit). Those stay on their own.
- **Who forms it.** The coordinator proposes a batch when several such tickets are ready at once, posts one line in the project chat and goes on without waiting; the owner can veto.
- **Working on it.** `--set-ticket` takes the batch ticket's ref. One commit per member's hand edits (model, Lua mirror, README and page notes), its message naming the member, then one commit for the regen and golden promote. Reverting a member's commit and re-running regen undoes it alone.
- **A member that goes wrong** (numbers look wrong, or it needs the owner) drops out: revert its commit, take it off the `Batch:` line, and it goes back to its own row. The rest carry on; the batch stops only if two or more drop.
- **Review.** The reviewers get the batch ticket followed by every member ticket, so each change is checked against its own member's Decisions. The three-review cap counts for the whole batch, not per member.
- **Closing.** On merge, `py tools/close_ticket.py <batch ref> --pr <N>` marks every member and the batch ticket done with the pull request number. The review log gets one row, for the batch.

## Dependencies

Each open ticket has a `Depends on:` line near the top. It starts with `none`, or with a comma list of the tickets it needs, written `<folder>/<NN>` (for example `model-fixes/13`), never by their place in PRIORITY.md, which shifts (its rows carry no numbers: the order is the row order). Text after a `;` or inside parentheses is free:

```
Depends on: none; confirm it is live first
Depends on: model-fixes/13 (both edit tank60), class-tuning-dec-2026/02 (tooltips); confirm it is live first
```

## Expected changes

Says what the work may move, so anything else that moves is a mistake. Write a few plain bullets for people, then one fenced block tagged `expected` that the tools read: one `key: value` line per key, values separated by commas.

````
## Expected changes

- Hunter numbers from level 40 up change; nothing else.

```expected
files: site/calc/py/model.py.txt, addon/ForeverToolset/Model/Hunter.lua, README.md
golden: beast-mastery-hunter 40-60, marksmanship-hunter 40-60
charts: beast-mastery-hunter, marksmanship-hunter
gear: none
pages: calc/beast-mastery-hunter/L40, calc/beast-mastery-hunter/L60, charts/dps
```
````

- `files`: globs of the hand-edited files that may change, or `none`.
- `golden` (the golden test cases), `charts` (the DPS Charts rows) and `gear` (the Gear Finder's results): `all`, `none`, or spec keys from `tools/data/classes.json`, each with an optional level (`60`) or level range (`40-60`).
- `pages` (the page views whose text changes, from `tools/page_snapshot.mjs`): `all`, `none`, or view names. `*` matches any run of characters, `/` included (`calc/*`, `calc/*/L60`), and a name without `*` also covers the views under it (`charts/dps` covers `charts/dps/st`). The views: `calc/<spec key>/L20`, `L40` and `L60` (the Shaman tank is `enhancement-shaman-tank`), `calc/import`, and `charts/dps/st`, `aoe`, `saoe`, `charts/tps/st`, `aoe`, `charts/hps/hps`, `oom`. Screenshots that differ are listed in the report, never failed, so they need no key.
- `lane`: `fast` for a fast-lane ticket (above); leave it out otherwise.
- A missing key means nothing in it may move. Unknown keys, unknown spec keys and levels outside 1-60 are errors. Tickets from before `pages` existed have no `pages` line, so no page text may change on them.
- Generated files that carry an allowed move (chart arrays, stat weights, addon `Data/*.lua`, the golden baseline) are allowed with it and are not listed.

`tools/verify.py` compares what actually moved since `main` with this block before every pull request, and blocks the pull request on anything outside it (see `docs/regen.md`). Commits are not gated (ticket agent-review/12).

`.scratch/` is not on GitHub, so the pull request body carries the block too: `py tools/pr_body.py` copies the ticket's ```` ```expected ```` fence into the body file, once, and the pull request hook blocks a body file whose block differs from the ticket's (see `docs/regen.md`). The CI check (`.github/workflows/verify.yml`) reads it from there, and fails a pull request with no valid block. Never edit the block in the body; the owner sees the block CI used at the top of its job summary before merging.

If the work needs more to move than the block allows, stop and ask the owner. Only with the owner's yes, widen the block and add a dated line under `## Comments` saying what was widened and why. Never widen it on your own, except for `files:` on a fast-lane ticket (above).

## Checking the tickets

`py tools/ticket_check.py` checks every ticket and `.scratch/PRIORITY.md`, and fails on any problem:

- every ticket has a `Status:` line with a value from `triage-labels.md`;
- an open ticket has a row in PRIORITY.md with the same status, and a valid `Depends on:` line whose refs name real tickets;
- a `done` or `wontfix` ticket has no row in PRIORITY.md, and every row names an existing ticket file, once;
- a `ready-for-agent` or `ready-for-human` ticket has a `Grilled:` date, a `## Decisions` section and a valid Expected changes block. A fast-lane ticket needs no `Grilled:` line, and its block must pass the fast-lane test.
- an open batch ticket follows the batch rules above;
- a `ready-for-agent` or `ready-for-human` ticket has no `## Draft ...` heading left, and no open ticket has both a draft and a real section of the same kind (Decisions, Expected changes).

Run it after editing tickets. `--self-test` checks the script itself on made-up tickets. Without a `.scratch/` folder it does nothing.

## When a skill says "publish to the issue tracker"

Create a new file under `.scratch/<feature-slug>/` (creating the directory if needed).

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The user will normally pass the path or the issue number directly.
