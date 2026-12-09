# Triage labels

Each issue file carries one `Status:` line near the top. The label strings are the mattpocock/skills defaults, used unchanged, plus `done`.

| `Status:` value | Meaning |
| --- | --- |
| `needs-triage` | The owner needs to evaluate this issue |
| `needs-info` | Waiting on the reporter for more information |
| `ready-for-agent` | Fully specified, ready for an agent to do unattended |
| `ready-for-human` | Requires human implementation |
| `wontfix` | Will not be actioned |
| `done` | Finished. Add where it landed, for example `done (PR #18, merged 2026-12-02)` |

A ticket drafted ahead of its grilling stays `needs-triage`; its `Drafted:` line and `## Draft ...` headings mark it (see `issue-tracker.md`, "Drafting ahead of the grilling").

When a skill mentions a triage role (for example "apply the AFK-ready triage label"), use the matching value from this table.
