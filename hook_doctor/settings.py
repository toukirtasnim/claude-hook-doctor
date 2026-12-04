"""Load and validate a Claude Code settings file's hooks section.

A settings file is strict JSON. Hooks live under the ``"hooks"`` key of
``~/.claude/settings.json`` (all projects), ``.claude/settings.json``
(one project, shared) or ``.claude/settings.local.json`` (one project,
private). ``~/.claude.json`` holds app state and is ignored for hooks.

The shape is three levels deep: event name, then a list of matcher
groups, then a list of hooks in each group::

    {
      "hooks": {
        "PreToolUse": [
          {"matcher": "Bash", "hooks": [{"type": "command", "command": "..."}]}
        ]
      }
    }

Every finding is a dict with ``level`` (``error`` / ``warning``),
``code``, ``location``, ``message`` and ``fix`` so the caller can print
it, and so ``--json`` output is machine-readable.
"""

import json
import os
import re
import shlex
import shutil

from .events import EVENT_LIST_DATE, KNOWN_EVENTS, is_known_event, suggest_event

# Shell builtins that shutil.which() cannot find but are valid as the
# first word of a hook command.
SHELL_BUILTINS = frozenset(
    ["cd", "echo", "test", "[", "pwd", "true", "false", "export", "source", ".", ":", "printf", "read"]
)

# Narrow patterns that almost always mean a real secret pasted into a
# hook command. Hooks run with the user's full permissions, so a secret
# here is readable by anything that can read the settings file.
SECRET_PATTERNS = [
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"), "Anthropic API key"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "AWS access key ID"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), "GitHub personal access token"),
    (re.compile(r"sk-[A-Za-z0-9]{20,}"), "API key starting with sk-"),
]

DEFAULT_SETTINGS_PATHS = [
    os.path.join(".claude", "settings.json"),
    os.path.join(os.path.expanduser("~"), ".claude", "settings.json"),
]


class SettingsResult(object):
    """The outcome of loading one settings file."""

    def __init__(self, path, data, findings, hooks):
        self.path = path
        self.data = data
        self.findings = findings
        # Flattened hooks: one dict per hook entry, in file order.
        self.hooks = hooks

    @property
    def errors(self):
        return [f for f in self.findings if f["level"] == "error"]

    @property
    def warnings(self):
        return [f for f in self.findings if f["level"] == "warning"]

    @property
    def verdict(self):
        if self.errors:
            return "fail"
        if self.warnings:
            return "warnings"
        return "pass"


def find_default_settings():
    """Return the first default settings file that exists, or None."""
    for path in DEFAULT_SETTINGS_PATHS:
        if os.path.exists(path):
            return path
    return None


def _finding(level, code, location, message, fix):
    return {
        "level": level,
        "code": code,
        "location": location,
        "message": message,
        "fix": fix,
    }


def _check_command(command, location, findings):
    """Validate one hook command string; append findings. Returns True if usable."""
    if not isinstance(command, str) or not command.strip():
        findings.append(
            _finding(
                "error",
                "empty-command",
                location,
                "Hook command is empty.",
                "Give the hook a command to run, e.g. \"python3 .claude/hooks/guard.py\".",
            )
        )
        return False
    try:
        parts = shlex.split(command)
    except ValueError as exc:
        findings.append(
            _finding(
                "error",
                "unparseable-command",
                location,
                "Hook command cannot be parsed: %s" % exc,
                "Quote paths with spaces and balance the quotes in the command string.",
            )
        )
        return False
    if not parts:
        findings.append(
            _finding(
                "error",
                "empty-command",
                location,
                "Hook command is empty.",
                "Give the hook a command to run.",
            )
        )
        return False
    first = parts[0]
    usable = True
    if "/" in first:
        expanded = os.path.expanduser(first)
        if not os.path.exists(expanded):
            findings.append(
                _finding(
                    "error",
                    "command-not-found",
                    location,
                    "Hook command not found: %s" % first,
                    "Fix the path, or install the script the hook calls.",
                )
            )
            usable = False
        elif not os.access(expanded, os.X_OK):
            findings.append(
                _finding(
                    "error",
                    "command-not-executable",
                    location,
                    "Hook command is not executable: %s" % first,
                    "Run: chmod +x %s" % first,
                )
            )
            usable = False
    elif shutil.which(first) is None and first not in SHELL_BUILTINS:
        findings.append(
            _finding(
                "error",
                "command-not-found",
                location,
                "Hook command not found on PATH: %s" % first,
                "Install %s, or fix the command name." % first,
            )
        )
        usable = False
    # Extra path-like arguments that do not exist are a warning, not an
    # error: they may be created later, or use a variable we cannot see.
    for token in parts[1:]:
        if "/" in token and not token.startswith(("-", "$")):
            expanded = os.path.expanduser(token)
            if not os.path.exists(expanded):
                findings.append(
                    _finding(
                        "warning",
                        "argument-not-found",
                        location,
                        "Hook command refers to a file that does not exist: %s" % token,
                        "Check the path, or run the hook from the directory it expects.",
                    )
                )
    for pattern, label in SECRET_PATTERNS:
        if pattern.search(command):
            findings.append(
                _finding(
                    "warning",
                    "possible-secret",
                    location,
                    "Hook command looks like it contains a %s." % label,
                    "Move the secret to an environment variable; hooks run with "
                    "your full permissions and anyone who can read this file can read it.",
                )
            )
            break
    return usable


def _validate_hooks(data, path, findings):
    """Validate the ``hooks`` object; return the flattened hook list."""
    hooks = []
    if "hooks" not in data:
        findings.append(
            _finding(
                "warning",
                "no-hooks",
                "hooks",
                "No \"hooks\" key in %s: no hooks are configured." % path,
                "Add a \"hooks\" object with an event, a matcher group and a command.",
            )
        )
        return hooks
    hooks_obj = data["hooks"]
    if not isinstance(hooks_obj, dict):
        findings.append(
            _finding(
                "error",
                "hooks-not-object",
                "hooks",
                "\"hooks\" must be an object keyed by event name, not %s."
                % type(hooks_obj).__name__,
                "Write it as {\"hooks\": {\"PreToolUse\": [{\"matcher\": \"Bash\", "
                "\"hooks\": [{\"type\": \"command\", \"command\": \"...\"}]}]}}.",
            )
        )
        return hooks
    if data.get("disableAllHooks") is True:
        findings.append(
            _finding(
                "error",
                "hooks-disabled",
                "disableAllHooks",
                "\"disableAllHooks\" is true: no hooks in this file will run.",
                "Set \"disableAllHooks\" to false, or remove it.",
            )
        )
    if data.get("allowManagedHooksOnly") is True:
        findings.append(
            _finding(
                "warning",
                "managed-hooks-only",
                "allowManagedHooksOnly",
                "\"allowManagedHooksOnly\" is true: only hooks from managed settings run here.",
                "Ask your workspace admin, or check the managed settings file.",
            )
        )
    for event, groups in hooks_obj.items():
        event_loc = "hooks.%s" % event
        if not is_known_event(event):
            suggestions = suggest_event(event)
            hint = ""
            if suggestions:
                hint = " Did you mean: %s?" % ", ".join(suggestions)
            findings.append(
                _finding(
                    "error",
                    "unknown-event",
                    event_loc,
                    "Unknown hook event \"%s\".%s" % (event, hint),
                    "Use one of: %s. Event list verified %s; if this is a newer "
                    "event, pass --allow-event %s." % (", ".join(KNOWN_EVENTS), EVENT_LIST_DATE, event),
                )
            )
        if not isinstance(groups, list):
            findings.append(
                _finding(
                    "error",
                    "event-not-list",
                    event_loc,
                    "Hooks for \"%s\" must be a list of matcher groups, not %s."
                    % (event, type(groups).__name__),
                    "Write it as \"%s\": [{\"matcher\": \"Bash\", \"hooks\": [...]}]." % event,
                )
            )
            continue
        if not groups:
            findings.append(
                _finding(
                    "warning",
                    "event-empty",
                    event_loc,
                    "No matcher groups under \"%s\": the event has no hooks." % event,
                    "Add a matcher group, or remove the empty event.",
                )
            )
        for group_index, group in enumerate(groups):
            group_loc = "%s[%d]" % (event_loc, group_index)
            if not isinstance(group, dict):
                findings.append(
                    _finding(
                        "error",
                        "group-not-object",
                        group_loc,
                        "Matcher group must be an object, not %s." % type(group).__name__,
                        "Write it as {\"matcher\": \"Bash\", \"hooks\": [{\"type\": \"command\", "
                        "\"command\": \"...\"}]}.",
                    )
                )
                continue
            matcher = group.get("matcher")
            if matcher is not None and not isinstance(matcher, str):
                findings.append(
                    _finding(
                        "error",
                        "matcher-not-string",
                        group_loc,
                        "\"matcher\" must be a string, not %s. A matcher written as an array "
                        "stops the whole file's hooks loading." % type(matcher).__name__,
                        "Write the matcher as one string, e.g. \"matcher\": \"Bash\" or "
                        "\"matcher\": \"Edit|Write\".",
                    )
                )
                matcher = None
            if isinstance(matcher, str):
                try:
                    re.compile(matcher)
                except re.error as exc:
                    findings.append(
                        _finding(
                            "error",
                            "matcher-bad-regex",
                            group_loc,
                            "Matcher \"%s\" is not a valid regular expression: %s" % (matcher, exc),
                            "Fix the pattern; matchers are regular expressions matched "
                            "against the tool name.",
                        )
                    )
            entries = group.get("hooks")
            if entries is None:
                findings.append(
                    _finding(
                        "error",
                        "group-no-hooks",
                        group_loc,
                        "Matcher group has no \"hooks\" list.",
                        "Add a \"hooks\" list with at least one hook, e.g. "
                        "{\"type\": \"command\", \"command\": \"...\"}.",
                    )
                )
                continue
            if not isinstance(entries, list):
                findings.append(
                    _finding(
                        "error",
                        "group-hooks-not-list",
                        group_loc,
                        "\"hooks\" in a matcher group must be a list, not %s."
                        % type(entries).__name__,
                        "Write it as \"hooks\": [{\"type\": \"command\", \"command\": \"...\"}].",
                    )
                )
                continue
            if not entries:
                findings.append(
                    _finding(
                        "warning",
                        "group-empty",
                        group_loc,
                        "Matcher group has an empty \"hooks\" list: it never runs anything.",
                        "Add a hook, or remove the empty group.",
                    )
                )
            for hook_index, entry in enumerate(entries):
                hook_loc = "%s.hooks[%d]" % (group_loc, hook_index)
                if not isinstance(entry, dict):
                    findings.append(
                        _finding(
                            "error",
                            "hook-not-object",
                            hook_loc,
                            "Hook must be an object, not %s." % type(entry).__name__,
                            "Write it as {\"type\": \"command\", \"command\": \"...\"}.",
                        )
                    )
                    continue
                hook_type = entry.get("type", "command")
                if hook_type != "command":
                    findings.append(
                        _finding(
                            "warning",
                            "non-command-hook",
                            hook_loc,
                            "Hook type \"%s\" is not a command hook, so it cannot be "
                            "run or simulated by this tool." % hook_type,
                            "Check a prompt or agent hook by hand in Claude Code.",
                        )
                    )
                    hooks.append(
                        {
                            "event": event,
                            "matcher": matcher,
                            "group_index": group_index,
                            "hook_index": hook_index,
                            "type": hook_type,
                            "command": entry.get("command", ""),
                            "timeout": entry.get("timeout"),
                            "location": hook_loc,
                        }
                    )
                    continue
                command = entry.get("command")
                if command is None:
                    findings.append(
                        _finding(
                            "error",
                            "missing-command",
                            hook_loc,
                            "Command hook has no \"command\".",
                            "Add \"command\": \"<what to run>\" to the hook.",
                        )
                    )
                else:
                    _check_command(command, hook_loc, findings)
                timeout = entry.get("timeout")
                if timeout is not None and (
                    not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0
                ):
                    findings.append(
                        _finding(
                            "error",
                            "bad-timeout",
                            hook_loc,
                            "\"timeout\" must be a positive number of seconds, not %r." % (timeout,),
                            "Set \"timeout\" to a number of seconds, e.g. 30, or remove it.",
                        )
                    )
                hooks.append(
                    {
                        "event": event,
                        "matcher": matcher,
                        "group_index": group_index,
                        "hook_index": hook_index,
                        "type": "command",
                        "command": command if isinstance(command, str) else "",
                        "timeout": timeout,
                        "location": hook_loc,
                    }
                )
    return hooks


def load_settings(path, allow_events=None):
    """Load and validate a settings file.

    Returns a SettingsResult. A missing file or invalid JSON is reported
    as an error finding, not raised, so the CLI can print it and exit 2.
    ``allow_events`` whitelists event names newer than the verified list.
    """
    findings = []
    if not os.path.exists(path):
        findings.append(
            _finding(
                "error",
                "file-not-found",
                path,
                "Settings file not found: %s" % path,
                "Pass a settings file with --settings, e.g. ~/.claude/settings.json "
                "or .claude/settings.json.",
            )
        )
        return SettingsResult(path, None, findings, [])
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            text = handle.read()
    except OSError as exc:
        findings.append(
            _finding(
                "error",
                "file-unreadable",
                path,
                "Cannot read settings file: %s" % exc,
                "Check the file permissions.",
            )
        )
        return SettingsResult(path, None, findings, [])
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        findings.append(
            _finding(
                "error",
                "invalid-json",
                path,
                "Invalid JSON: %s (line %d, column %d)."
                % (exc.msg, exc.lineno, exc.colno),
                "Settings files are strict JSON: no trailing commas and no // "
                "comments. Check with: jq . %s" % path,
            )
        )
        return SettingsResult(path, None, findings, [])
    if os.path.basename(path) == ".claude.json" and isinstance(data, dict) and "hooks" in data:
        findings.append(
            _finding(
                "error",
                "wrong-file",
                path,
                "\"hooks\" in .claude.json will never load: that file holds app state, "
                "not settings.",
                "Move the \"hooks\" object to ~/.claude/settings.json (all projects) "
                "or .claude/settings.json (one project).",
            )
        )
    if not isinstance(data, dict):
        findings.append(
            _finding(
                "error",
                "settings-not-object",
                path,
                "Settings file must be a JSON object, not %s." % type(data).__name__,
                "Make the top level an object, e.g. {\"hooks\": {...}}.",
            )
        )
        return SettingsResult(path, data, findings, [])
    # Whitelisted newer events skip the unknown-event error.
    hooks = _validate_hooks(data, path, findings)
    if allow_events:
        allow = set(allow_events)
        findings = [
            f
            for f in findings
            if not (f["code"] == "unknown-event" and f["location"].split(".")[-1] in allow)
        ]
    return SettingsResult(path, data, findings, hooks)
