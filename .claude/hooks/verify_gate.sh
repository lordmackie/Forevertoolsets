#!/usr/bin/env bash
# PreToolUse hook on Bash and PowerShell (ticket agent-review/03): runs tools/verify.py before `gh pr create` (full)
# and blocks the command (exit 2, reason on stderr) when verify fails. Commits are not gated (ticket agent-review/12).
# A `gh pr edit` that sets the body gets the body-file fence check only (ticket agent-review/14).
# The cheap text test below keeps every other command from starting Python; verify.py --hook makes the real decision.
input=$(cat)
case "$input" in
  *"pr create"*|*"pr edit"*) ;;
  *) exit 0 ;;
esac
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || { echo "verify hook: cannot find the project folder" >&2; exit 2; }
if command -v py >/dev/null 2>&1; then PY=py; else PY=python3; fi
printf '%s' "$input" | "$PY" tools/verify.py --hook
rc=$?
case $rc in
  0|2) exit $rc ;;
  *) echo "verify hook: tools/verify.py could not run (exit $rc), so the command is blocked" >&2; exit 2 ;;
esac
