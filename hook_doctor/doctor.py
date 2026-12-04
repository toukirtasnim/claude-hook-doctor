"""Doctor: layer-by-layer diagnosis of one hook that does not fire.

When a hook "doesn't fire", four different failures share the name, and
the debugging order matters: check loading, then the event, then the
matcher, then the handler. This module walks those layers in order and
reports the first one that fails, with the exact fix.
"""

import json
import re

from .events import COMMON_TOOLS, is_known_event, suggest_event
from .simulate import build_event_input, matcher_matches, run_hook, interpret
from .settings import load_settings


def _layer(name, status, detail, fix=""):
    return {"layer": name, "status": status, "detail": detail, "fix": fix}


def diagnose(settings_path, event, matcher=None, tool=None, tool_input=None,
             run=True, allow_events=None):
    """Diagnose one hook. Returns a report dict with ``layers`` and ``overall``.

    ``overall`` is ``pass`` (every layer passes: the hook should fire),
    ``fail`` (a layer fails) or ``not-found`` (the hook is not in the file).
    """
    result = load_settings(settings_path, allow_events=allow_events)
    layers = []

    # Layer 1 — Loaded: is the file valid, and is the hook in it?
    if result.data is None:
        problem = result.errors[0] if result.errors else {"message": "Could not load settings.", "fix": ""}
        layers.append(
            _layer("1. Loaded", "fail", problem["message"], problem.get("fix", ""))
        )
        return {"settings": settings_path, "event": event, "matcher": matcher,
                "overall": "fail", "layers": layers}
    event_groups = result.data.get("hooks", {}) if isinstance(result.data.get("hooks"), dict) else {}
    if event not in event_groups:
        present = ", ".join(sorted(event_groups)) if event_groups else "none"
        layers.append(
            _layer(
                "1. Loaded",
                "fail",
                "No hooks for event \"%s\" in %s. Events present: %s." % (event, settings_path, present),
                "Add a \"%s\" entry under \"hooks\", or check the event name "
                "spelling: run /hooks in Claude Code to see what loaded." % event,
            )
        )
        return {"settings": settings_path, "event": event, "matcher": matcher,
                "overall": "not-found", "layers": layers}
    groups = event_groups[event]
    # Shape errors in this event (an array matcher, a missing hooks list)
    # fail loading before any matcher lookup: a matcher written as an
    # array is exactly why the hook never appears in /hooks.
    file_errors = [f for f in result.errors if f["location"].startswith("hooks.%s" % event)]
    shape_error = next(
        (f for f in file_errors if f["code"] in ("event-not-list", "group-not-object", "matcher-not-string", "group-no-hooks", "group-hooks-not-list", "hook-not-object", "missing-command")),
        None,
    )
    if shape_error is not None:
        layers.append(_layer("1. Loaded", "fail", shape_error["message"], shape_error["fix"]))
        return {"settings": settings_path, "event": event, "matcher": matcher,
                "overall": "fail", "layers": layers}
    if matcher is not None:
        groups = [g for g in groups if isinstance(g, dict) and g.get("matcher") == matcher]
        if not groups:
            layers.append(
                _layer(
                    "1. Loaded",
                    "fail",
                    "No matcher group with matcher \"%s\" under \"%s\"." % (matcher, event),
                    "Check the matcher string in the settings file, or run /hooks "
                    "in Claude Code to see the matchers that loaded.",
                )
            )
            return {"settings": settings_path, "event": event, "matcher": matcher,
                    "overall": "not-found", "layers": layers}
    layers.append(
        _layer(
            "1. Loaded",
            "pass",
            "Settings file is valid JSON and a hook for \"%s\" is configured." % event,
        )
    )

    # Layer 2 — Event: is the event name one Claude Code knows?
    if not is_known_event(event) and not (allow_events and event in allow_events):
        suggestions = suggest_event(event)
        hint = (" Did you mean: %s?" % ", ".join(suggestions)) if suggestions else ""
        layers.append(
            _layer(
                "2. Event",
                "fail",
                "Unknown hook event \"%s\".%s A misspelt event costs only that "
                "entry: Claude Code shows a Settings Warning and loads the rest."
                % (event, hint),
                "Fix the event name. Run /hooks in Claude Code to confirm it loads.",
            )
        )
        return {"settings": settings_path, "event": event, "matcher": matcher,
                "overall": "fail", "layers": layers}
    layers.append(_layer("2. Event", "pass", "\"%s\" is a known hook event." % event))

    # Layer 3 — Matcher: does the matcher match the tool that runs?
    hooks = [h for h in result.hooks if h["event"] == event]
    if matcher is not None:
        hooks = [h for h in hooks if h["matcher"] == matcher]
    matchers = sorted({h["matcher"] for h in hooks if h["matcher"] is not None})
    if tool is not None:
        matching = [h for h in hooks if matcher_matches(h["matcher"], tool)]
        if not matching:
            shown = matchers[0] if matchers else "(no matcher: matches every tool)"
            layers.append(
                _layer(
                    "3. Matcher",
                    "fail",
                    "Matcher \"%s\" does not match tool \"%s\". Matchers are "
                    "case-sensitive regular expressions on the tool name."
                    % (shown, tool),
                    "Fix the matcher, e.g. \"matcher\": \"Bash\" for shell commands "
                    "or \"matcher\": \"Edit|Write\" for file writes.",
                )
            )
            return {"settings": settings_path, "event": event, "matcher": matcher,
                    "overall": "fail", "layers": layers}
        layers.append(
            _layer(
                "3. Matcher",
                "pass",
                "%d hook(s) match tool \"%s\"." % (len(matching), tool),
            )
        )
    else:
        if not matchers:
            layers.append(
                _layer(
                    "3. Matcher",
                    "pass",
                    "No matcher on these hooks: they fire for every occurrence of \"%s\"." % event,
                )
            )
        else:
            hits = {}
            for name in COMMON_TOOLS:
                if any(matcher_matches(m, name) for m in matchers):
                    hits[name] = True
            if hits:
                layers.append(
                    _layer(
                        "3. Matcher",
                        "pass",
                        "Matcher(s) %s match these common tools: %s. (No --tool given, "
                        "so this is a guess: pass --tool <name> to test one tool.)"
                        % (", ".join('"%s"' % m for m in matchers), ", ".join(sorted(hits))),
                    )
                )
            else:
                layers.append(
                    _layer(
                        "3. Matcher",
                        "fail",
                        "Matcher(s) %s match none of the common tools (%s)."
                        % (", ".join('"%s"' % m for m in matchers), ", ".join(COMMON_TOOLS)),
                        "Fix the matcher: it is a case-sensitive regular expression "
                        "on the tool name, e.g. \"Bash\" or \"Edit|Write\".",
                    )
                )
                return {"settings": settings_path, "event": event, "matcher": matcher,
                        "overall": "fail", "layers": layers}

    # Layer 4 — Handler: does the hook command run, and does its answer reach Claude?
    if not run:
        layers.append(
            _layer("4. Handler", "skip", "Not run: --no-run was given.")
        )
        return {"settings": settings_path, "event": event, "matcher": matcher,
                "overall": "pass", "layers": layers}
    target = [h for h in hooks if h["type"] == "command"]
    if tool is not None:
        target = [h for h in target if matcher_matches(h["matcher"], tool)]
    if not target:
        layers.append(
            _layer(
                "4. Handler",
                "skip",
                "No command hooks to run for this tool call.",
            )
        )
        return {"settings": settings_path, "event": event, "matcher": matcher,
                "overall": "pass", "layers": layers}
    payload = build_event_input(event, tool or "", tool_input if tool_input is not None else {})
    failed = None
    for hook in target:
        timeout = hook["timeout"] if hook.get("timeout") else 30
        hook_run = run_hook(hook["command"], payload, timeout)
        verdict = interpret(event, hook_run)
        if verdict["decision"] == "error":
            failed = (hook, hook_run, verdict)
            break
    if failed is not None:
        hook, hook_run, verdict = failed
        detail = "%s (command: %s)" % (verdict["reason"], hook["command"])
        if hook_run.stderr.strip():
            detail += " Stderr: %s" % hook_run.stderr.strip()
        layers.append(
            _layer(
                "4. Handler",
                "fail",
                detail,
                verdict["detail"] or "Run the command by hand with sample JSON on "
                "stdin to see the failure.",
            )
        )
        return {"settings": settings_path, "event": event, "matcher": matcher,
                "overall": "fail", "layers": layers}
    layers.append(
        _layer(
            "4. Handler",
            "pass",
            "%d command hook(s) ran and answered cleanly for this tool call." % len(target),
        )
    )
    return {"settings": settings_path, "event": event, "matcher": matcher,
            "overall": "pass", "layers": layers}
