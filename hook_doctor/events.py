"""Claude Code hook events.

The event names and blocking flags below follow the official hooks
reference's per-event table, as reproduced in the independent hooks
guide checked on 2026-11-30 (scriptxeno.github.io, "Claude Code Hooks:
12 Working Examples"). That guide states there are 34 hook events.

"Can block" means exit code 2 from a hook blocks the action. Two
events are special:

- ``PermissionRequest`` decides via JSON only: exit 2 does not block
  it, but a JSON ``permissionDecision`` of ``"deny"`` does.
- ``WorktreeCreate`` and ``WorktreeRemove`` block on any non-zero exit,
  not just exit code 2.
"""

import difflib

# Date this list was verified against the published guides.
EVENT_LIST_DATE = "2026-11-30"

KNOWN_EVENTS = [
    "ConfigChange",
    "CwdChanged",
    "DirectoryAdded",
    "Elicitation",
    "ElicitationResult",
    "FileChanged",
    "InstructionsLoaded",
    "MessageDisplay",
    "Notification",
    "PermissionDenied",
    "PermissionRequest",
    "PostCompact",
    "PostModelSwitch",
    "PostToolBatch",
    "PostToolUse",
    "PostToolUseFailure",
    "PreCompact",
    "PreModelSwitch",
    "PreSkillShellCommand",
    "PreToolUse",
    "SessionEnd",
    "SessionStart",
    "Setup",
    "Stop",
    "StopFailure",
    "SubagentStart",
    "SubagentStop",
    "TaskCompleted",
    "TaskCreated",
    "TeammateIdle",
    "UserPromptExpansion",
    "UserPromptSubmit",
    "WorktreeCreate",
    "WorktreeRemove",
]

# Events where exit code 2 from a hook blocks the action, from the
# hooks reference per-event table. ConfigChange blocks except for
# policy settings.
BLOCKING_EVENTS = frozenset(
    [
        "ConfigChange",
        "Elicitation",
        "ElicitationResult",
        "PreCompact",
        "PreModelSwitch",
        "PreSkillShellCommand",
        "PreToolUse",
        "PostToolBatch",
        "Stop",
        "SubagentStop",
        "TaskCompleted",
        "TaskCreated",
        "TeammateIdle",
        "UserPromptExpansion",
        "UserPromptSubmit",
        "WorktreeCreate",
        "WorktreeRemove",
    ]
)

# Events where ANY non-zero exit blocks the action, not just exit 2.
NONZERO_BLOCKING_EVENTS = frozenset(["WorktreeCreate", "WorktreeRemove"])

# Events where a JSON permissionDecision of "deny" blocks the action.
# PreToolUse answers with hookSpecificOutput; PermissionRequest decides
# via JSON only.
JSON_DECISION_EVENTS = frozenset(["PreToolUse", "PermissionRequest"])

# Tool names used to show what a matcher would match when the user does
# not give a tool name. All of these are named in the hooks guides.
COMMON_TOOLS = ["Bash", "Read", "Edit", "Write", "Glob", "Grep"]


def suggest_event(name):
    """Return up to 3 close matches for a possibly misspelt event name."""
    return difflib.get_close_matches(name, KNOWN_EVENTS, n=3, cutoff=0.6)


def is_known_event(name):
    """Return True if *name* is a hook event in the verified list."""
    return name in KNOWN_EVENTS


def can_block(event):
    """Return True if exit code 2 blocks the action for this event."""
    return event in BLOCKING_EVENTS
