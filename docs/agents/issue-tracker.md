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

1. Write it as a ticket under the matching `.scratch/<feature-slug>/issues/`, or under a new feature folder, with `Status: needs-triage`. Slot it into `.scratch/PRIORITY.md` by that file's ordering rules, with its dependencies.
2. Grill the ticket with the owner using the `mattpocock-skills:grilling` skill. The step is done when the owner agrees with the plan.
3. Record the outcome in the ticket: a `Grilled: <date>` line under `Status:` and a `## Decisions (grilling, <date>)` section. Then set the `Status:` that the owner agreed (usually `ready-for-agent`).
4. Start the work. Only `ready-for-agent` and `ready-for-human` tickets are ready to work on.

Anything found while grilling or working that falls outside the ticket becomes a new ticket and goes through the same steps.

## When a skill says "publish to the issue tracker"

Create a new file under `.scratch/<feature-slug>/` (creating the directory if needed).

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The user will normally pass the path or the issue number directly.
