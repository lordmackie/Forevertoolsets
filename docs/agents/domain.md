# Domain docs

This is a single-context repo: one `GLOSSARY.md` at the repo root, and decisions in `docs/adr/` (`0001-slug.md`, `0002-slug.md`, …).

## Before exploring the model or proposing a design change

- Read `GLOSSARY.md`.
- Read the ADRs in `docs/adr/` that touch the area you are about to work in.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, either you're inventing language the project doesn't use (reconsider), or there's a real gap (note it for the `domain-modeling` skill).

## Flag ADR conflicts

If your output contradicts an existing ADR, say so explicitly instead of silently overriding it:

> _Contradicts ADR-0007 (the 0.5% weapon margin), but worth reopening because…_

## Recording a new decision

The owner's standing decisions are ADRs. When the owner makes a new one, add an ADR with the date and the reason, and state the resulting rule in the skill it belongs to, without the history.
