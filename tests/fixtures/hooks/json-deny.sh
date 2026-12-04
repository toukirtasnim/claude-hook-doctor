#!/bin/sh
# Fixture hook: answers with a JSON deny, exit 0.
printf '%s' '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "fixture deny"}}'
exit 0
