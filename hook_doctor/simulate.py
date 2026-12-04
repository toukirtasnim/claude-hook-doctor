"""Simulate a Claude Code tool call through a settings file's hooks.

A hook receives the tool call as JSON on stdin and answers with an exit
code (0 = no objection, 2 = block on events that can block, 1 = a
non-blocking error: the action still goes ahead) or with a JSON object
on stdout. For PreToolUse, and for PermissionRequest (which decides via
JSON only), a JSON answer can also deny the call::

    {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                            "permissionDecision": "deny",
                            "permissionDecisionReason": "..."}}

On WorktreeCreate and WorktreeRemove, any non-zero exit blocks the
action, not just exit code 2.

``simulate`` runs the matched hook commands for real, exactly as Claude
Code would, and reports BLOCKED / ALLOWED / ERROR per hook. Pass
``run=False`` to only report which hooks would match, without executing
anything.
"""

import json
import os
import re
import subprocess

from .events import BLOCKING_EVENTS, JSON_DECISION_EVENTS, NONZERO_BLOCKING_EVENTS, can_block

# How long a hook may run in a simulation when the hook sets no timeout.
DEFAULT_TIMEOUT_SECONDS = 30


def build_event_input(event, tool, tool_input, cwd=None):
    """Build the JSON object a hook would receive on stdin.

    The real payload also carries a session id and transcript path; the
    simulation marks itself as such instead of inventing those values.
    """
    return {
        "session_id": "hook-doctor-simulation",
        "cwd": cwd or os.getcwd(),
        "hook_event_name": event,
        "tool_name": tool,
        "tool_input": tool_input,
    }


def matcher_matches(matcher, tool):
    """Return True if a matcher matches a tool name.

    No matcher means "every tool". Matchers are regular expressions
    matched against the tool name, and they are case-sensitive.
    """
    if matcher is None:
        return True
    try:
        return re.search(matcher, tool) is not None
    except re.error:
        return False


def find_matches(hooks, event, tool):
    """Return the hooks that would fire for this event and tool name."""
    return [
        hook
        for hook in hooks
        if hook["event"] == event and matcher_matches(hook["matcher"], tool)
    ]


class HookRun(object):
    """The outcome of running one hook command."""

    def __init__(self, exit_code, stdout, stderr, timed_out=False):
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.timed_out = timed_out


def run_hook(command, payload, timeout):
    """Run one hook command with the event JSON on stdin.

    A leading BOM is stripped from the payload, matching what a pipe
    from Windows PowerShell can produce. The command is run through the
    shell, exactly as Claude Code runs hook commands.
    """
    text = json.dumps(payload)
    try:
        proc = subprocess.run(
            command,
            shell=True,
            input=text,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return HookRun(proc.returncode, proc.stdout, proc.stderr)
    except subprocess.TimeoutExpired as exc:
        return HookRun(
            None,
            (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""),
            (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""),
            timed_out=True,
        )
    except OSError as exc:
        return HookRun(None, "", "Could not start hook command: %s" % exc)


def _parse_stdout_json(stdout):
    """Parse stdout as JSON, tolerating a leading BOM. Returns (obj, error)."""
    stripped = stdout.lstrip("\ufeff").strip()
    if not stripped:
        return None, None
    try:
        return json.loads(stripped), None
    except json.JSONDecodeError as exc:
        if stripped.startswith("{"):
            return None, "hook printed invalid JSON on stdout: %s" % exc.msg
        return None, None


def interpret(event, run):
    """Interpret one hook run.

    Returns a dict with ``decision`` (``blocked`` / ``allowed`` /
    ``error``), ``reason`` and ``detail``.
    """
    if run.timed_out:
        return {
            "decision": "error",
            "reason": "Hook timed out.",
            "detail": "The hook did not finish in time. The action goes ahead; "
            "raise the hook's \"timeout\" or make the command faster.",
        }
    if run.exit_code is None:
        return {
            "decision": "error",
            "reason": "Hook command could not start.",
            "detail": run.stderr.strip(),
        }
    if run.exit_code != 0 and event in NONZERO_BLOCKING_EVENTS:
        return {
            "decision": "blocked",
            "reason": "Hook exited %d, and any non-zero exit blocks %s."
            % (run.exit_code, event),
            "detail": (run.stderr.strip() or run.stdout.strip()),
        }
    if run.exit_code == 2:
        if can_block(event):
            return {
                "decision": "blocked",
                "reason": "Hook exited 2, which blocks the %s tool call." % event,
                "detail": (run.stderr.strip() or run.stdout.strip()),
            }
        return {
            "decision": "error",
            "reason": "Hook exited 2, but exit 2 does not block %s." % event,
            "detail": "Exit 2 blocks on: %s. "
            "On %s the action goes ahead; treat exit 2 here as a hook error. %s"
            % (", ".join(sorted(BLOCKING_EVENTS)), event, run.stderr.strip()),
        }
    if run.exit_code == 1:
        return {
            "decision": "error",
            "reason": "Hook exited 1: a non-blocking error. The action goes ahead.",
            "detail": "Exit 1 never blocks anything. If this hook is meant to "
            "enforce a rule, make it exit 2 (or answer with JSON) instead. %s"
            % run.stderr.strip(),
        }
    if run.exit_code != 0:
        return {
            "decision": "error",
            "reason": "Hook exited %d." % run.exit_code,
            "detail": "Any exit code other than 0, 1 or 2 is a hook error and "
            "does not block the action. %s" % run.stderr.strip(),
        }
    # Exit 0: look for a JSON decision on stdout.
    parsed, json_error = _parse_stdout_json(run.stdout)
    if json_error is not None:
        return {
            "decision": "error",
            "reason": json_error,
            "detail": "A hook that answers with JSON must print valid JSON. "
            "Plain text on stdout is ignored by Claude Code.",
        }
    if isinstance(parsed, dict):
        specific = parsed.get("hookSpecificOutput")
        if isinstance(specific, dict) and specific.get("permissionDecision") == "deny":
            if event in JSON_DECISION_EVENTS:
                return {
                    "decision": "blocked",
                    "reason": "Hook answered with a JSON deny for %s." % event,
                    "detail": specific.get("permissionDecisionReason", ""),
                }
            return {
                "decision": "allowed",
                "reason": "Hook answered with a JSON deny, but only PreToolUse and "
                "PermissionRequest act on it.",
                "detail": "On %s the deny is ignored and the action goes ahead."
                % event,
            }
    return {
        "decision": "allowed",
        "reason": "Hook exited 0 with no objection.",
        "detail": "Exit 0 does not approve the tool call: the normal permission "
        "flow still applies.",
    }


def simulate(hooks, event, tool, tool_input, run=True, timeout=None):
    """Simulate one tool call through the hooks for *event*.

    Returns a report dict. ``overall`` is ``blocked``, ``allowed``,
    ``error`` or ``no-match``. Nothing is executed when ``run`` is False.
    """
    matched = find_matches(hooks, event, tool)
    if not matched:
        return {
            "event": event,
            "tool": tool,
            "overall": "no-match",
            "reason": "No hook matches this tool call.",
            "detail": "No hook for %s has a matcher that matches \"%s\". "
            "Check the matcher: it is a case-sensitive regular expression "
            "on the tool name." % (event, tool),
            "hooks": [],
        }
    payload = build_event_input(event, tool, tool_input)
    results = []
    overall = "allowed"
    for hook in matched:
        if hook["type"] != "command":
            results.append(
                {
                    "location": hook["location"],
                    "command": hook["command"],
                    "decision": "error",
                    "reason": "Hook type \"%s\" cannot be run by this tool." % hook["type"],
                    "detail": "Only command hooks can be simulated; check a prompt "
                    "or agent hook by hand.",
                }
            )
            if overall == "allowed":
                overall = "error"
            continue
        hook_timeout = timeout
        if hook_timeout is None:
            hook_timeout = hook["timeout"] if hook.get("timeout") else DEFAULT_TIMEOUT_SECONDS
        if run:
            hook_run = run_hook(hook["command"], payload, hook_timeout)
            verdict = interpret(event, hook_run)
        else:
            verdict = {
                "decision": "allowed",
                "reason": "Dry run: hook matches but was not executed (--no-run).",
                "detail": "Run without --no-run to execute it and see its decision.",
            }
            hook_run = HookRun(None, "", "")
        results.append(
            {
                "location": hook["location"],
                "command": hook["command"],
                "exit_code": hook_run.exit_code,
                "stdout": hook_run.stdout,
                "stderr": hook_run.stderr,
                "timed_out": hook_run.timed_out,
                "decision": verdict["decision"],
                "reason": verdict["reason"],
                "detail": verdict["detail"],
            }
        )
        if verdict["decision"] == "blocked":
            overall = "blocked"
        elif verdict["decision"] == "error" and overall == "allowed":
            overall = "error"
    if overall == "blocked":
        reason = "At least one hook blocks this tool call."
    elif overall == "error":
        reason = "A hook errored, but nothing blocks the tool call."
    else:
        reason = "No hook blocks this tool call."
    return {
        "event": event,
        "tool": tool,
        "overall": overall,
        "reason": reason,
        "detail": "",
        "hooks": results,
    }
