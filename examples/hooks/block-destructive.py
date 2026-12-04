#!/usr/bin/env python3
"""Demo PreToolUse hook: block destructive shell commands.

Reads the tool call as JSON on stdin. Answers with a JSON deny when the
command is destructive, and exits 0 (no objection) otherwise. Exit 0
does not approve the tool call: the normal permission flow still applies.

This is a demo shipped with claude-hook-doctor, not a sandbox: it only
reads the command and prints a decision. It never runs the command.
"""

import json
import re
import sys

# Each rule is (name, pattern). Patterns are matched against the whole
# command string, including chained commands after ; && || and pipes.
RULES = [
    ("recursive delete (rm -r / -rf)",
     re.compile(r"\brm\s+(?:-\S+\s+)*(?:-[a-z]*r[a-z]*|--recursive)(?:\s|$)", re.IGNORECASE)),
    ("force push (git push --force / -f)",
     re.compile(r"\bgit\b[^|;&\n]*\bpush\b[^|;&\n]*--force\b", re.IGNORECASE)),
    ("force push (git push -f)",
     re.compile(r"\bgit\b[^|;&\n]*\bpush\b[^|;&\n]*\s-f(?:\s|$)", re.IGNORECASE)),
    ("hard reset (git reset --hard)",
     re.compile(r"\bgit\b[^|;&\n]*\breset\b[^|;&\n]*--hard\b", re.IGNORECASE)),
    ("force clean (git clean -f)",
     re.compile(r"\bgit\b[^|;&\n]*\bclean\b[^|;&\n]*-[a-z]*f", re.IGNORECASE)),
    ("download piped into a shell (curl/wget | sh)",
     re.compile(r"\b(?:curl|wget)\b[^|;&\n]*\|\s*(?:sh|bash)\b", re.IGNORECASE)),
]


def main():
    try:
        payload = json.loads(sys.stdin.read().lstrip("\ufeff"))
    except (json.JSONDecodeError, ValueError):
        # Unreadable input: no opinion, let the permission flow decide.
        return 0
    if not isinstance(payload, dict):
        return 0
    command = ""
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, dict):
        command = str(tool_input.get("command", ""))
    for name, pattern in RULES:
        if pattern.search(command):
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": (
                        "Blocked by block-destructive.py: %s. "
                        "That command is destructive; run it yourself if you really mean it."
                        % name
                    ),
                }
            }))
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
