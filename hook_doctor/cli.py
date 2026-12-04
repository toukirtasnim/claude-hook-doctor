"""Command-line interface for claude-hook-doctor.

Exit codes:
  check:    0 = all hooks pass, 1 = warnings only, 2 = a hook fails
            (or the file is missing / invalid JSON).
  simulate: 0 = no hook blocks the tool call, 1 = a hook errored,
            2 = a hook blocks the tool call, 3 = no hook matches it.
  doctor:   0 = every layer passes, 2 = a layer fails,
            3 = the hook is not in the settings file.
"""

import argparse
import json
import os
import sys

from . import __version__
from .doctor import diagnose
from .events import EVENT_LIST_DATE
from .settings import DEFAULT_SETTINGS_PATHS, find_default_settings, load_settings
from .simulate import simulate


def _resolve_settings(given):
    """Return the settings path to use, or print an error and return None."""
    if given:
        return given
    found = find_default_settings()
    if found:
        return found
    print(
        "No settings file found. Looked in: %s" % ", ".join(DEFAULT_SETTINGS_PATHS),
        file=sys.stderr,
    )
    print("Pass a settings file with --settings, e.g. --settings ~/.claude/settings.json",
          file=sys.stderr)
    return None


def _parse_input(args):
    """Parse --input / --input-file into a tool_input dict."""
    if args.input_file:
        try:
            with open(args.input_file, "r", encoding="utf-8") as handle:
                raw = handle.read()
        except OSError as exc:
            print("Cannot read --input-file: %s" % exc, file=sys.stderr)
            return None
    elif args.input:
        raw = args.input
    else:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        print("Invalid JSON in tool input: %s" % exc, file=sys.stderr)
        return None
    if not isinstance(parsed, dict):
        print("Tool input must be a JSON object, not %s." % type(parsed).__name__,
              file=sys.stderr)
        return None
    return parsed


def _print_findings(result):
    for finding in result.findings:
        level = finding["level"].upper()
        print("[%s] %s: %s" % (level, finding["location"], finding["message"]))
        print("       Fix: %s" % finding["fix"])
    print()
    print("%s: %d hook(s) checked, %d error(s), %d warning(s)."
          % (result.path, len(result.hooks), len(result.errors), len(result.warnings)))


def cmd_check(args):
    path = _resolve_settings(args.settings)
    if path is None:
        return 2
    result = load_settings(path, allow_events=args.allow_event)
    if args.json:
        print(json.dumps({
            "settings": path,
            "verdict": result.verdict,
            "hooks_checked": len(result.hooks),
            "errors": len(result.errors),
            "warnings": len(result.warnings),
            "findings": result.findings,
        }, indent=2))
    else:
        if not result.findings:
            print("OK: %s — %d hook(s), no problems found." % (path, len(result.hooks)))
        else:
            _print_findings(result)
        if result.verdict == "pass":
            print("Verdict: PASS")
        elif result.verdict == "warnings":
            if not result.hooks:
                print("Verdict: WARNINGS — no hooks are configured, so there is nothing to check.")
            else:
                print("Verdict: WARNINGS — hooks will load, but fix the warnings.")
        else:
            print("Verdict: FAIL — fix the errors above; a failing hook will not fire.")
    return {"pass": 0, "warnings": 1, "fail": 2}[result.verdict]


def cmd_simulate(args):
    path = _resolve_settings(args.settings)
    if path is None:
        return 2
    tool_input = _parse_input(args)
    if tool_input is None:
        return 2
    result = load_settings(path, allow_events=args.allow_event)
    if result.data is None:
        for finding in result.errors:
            print("[ERROR] %s: %s" % (finding["location"], finding["message"]), file=sys.stderr)
        return 2
    report = simulate(result.hooks, args.event, args.tool, tool_input,
                      run=not args.no_run)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Simulating %s on tool \"%s\" (settings: %s)" % (args.event, args.tool, path))
        print("Note: hook commands run for real unless --no-run is given. "
              "Only simulate hooks you have read.")
        print()
        if not report["hooks"]:
            print("No hook matches this tool call.")
            print("Fix: %s" % report["detail"])
        for item in report["hooks"]:
            print("- %s (%s)" % (item["location"], item["command"] or "(no command)"))
            if args.no_run:
                print("  %s" % item["reason"])
            else:
                print("  exit %s -> %s: %s"
                      % (item["exit_code"], item["decision"].upper(), item["reason"]))
                if item["stderr"].strip():
                    print("  stderr: %s" % item["stderr"].strip())
                if item["detail"]:
                    print("  %s" % item["detail"])
        print()
        print("Overall: %s — %s" % (report["overall"].upper(), report["reason"]))
    return {"allowed": 0, "error": 1, "blocked": 2, "no-match": 3}[report["overall"]]


def cmd_doctor(args):
    path = _resolve_settings(args.settings)
    if path is None:
        return 2
    tool_input = _parse_input(args)
    if tool_input is None:
        return 2
    report = diagnose(path, args.event, matcher=args.matcher, tool=args.tool,
                      tool_input=tool_input, run=not args.no_run,
                      allow_events=args.allow_event)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Diagnosing hook for event \"%s\"%s (settings: %s)"
              % (args.event,
                 (" with matcher \"%s\"" % args.matcher) if args.matcher else "",
                 path))
        if not args.no_run:
            print("Note: the handler layer runs your hook command for real. "
                  "Only diagnose hooks you have read; pass --no-run to skip running it.")
        print()
        for layer in report["layers"]:
            mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}.get(layer["status"], layer["status"])
            print("[%s] %s" % (mark, layer["layer"]))
            print("       %s" % layer["detail"])
            if layer["fix"]:
                print("       Fix: %s" % layer["fix"])
        print()
        if report["overall"] == "pass":
            skipped = any(layer["status"] == "skip" for layer in report["layers"])
            if skipped:
                print("Overall: PASS — every checked layer passes. The Handler layer "
                      "was skipped with --no-run, so re-run without it to check the handler.")
            else:
                print("Overall: PASS — every layer passes, so the hook should fire.")
            print("If it still does not fire in Claude Code, run /hooks to confirm "
                  "it loaded, then run: claude --debug-file /tmp/claude.log")
        elif report["overall"] == "not-found":
            print("Overall: NOT FOUND — the hook is not in this settings file.")
        else:
            print("Overall: FAIL — fix the failing layer above, then re-run this command.")
    return {"pass": 0, "fail": 2, "not-found": 3}[report["overall"]]


def build_parser():
    parser = argparse.ArgumentParser(
        prog="hook-doctor",
        description="Find out why your Claude Code hook is not firing. "
        "Checks loading, event, matcher and handler in order, then tells "
        "you the exact fix. Offline; nothing is sent anywhere.",
    )
    parser.add_argument("--version", action="version",
                        version="hook-doctor %s (event list verified %s)"
                        % (__version__, EVENT_LIST_DATE))
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser(
        "check", help="Validate a settings file's hooks: events, matchers, commands.")
    p_check.add_argument("settings", nargs="?", default=None,
                         help="Settings file to check (default: .claude/settings.json, "
                         "then ~/.claude/settings.json).")
    p_check.add_argument("--settings", dest="settings_opt", default=None,
                         help="Same as the positional settings file.")
    p_check.add_argument("--allow-event", action="append", default=[],
                         help="Whitelist an event name newer than the verified list.")
    p_check.add_argument("--json", action="store_true", help="Print the report as JSON.")
    p_check.set_defaults(func=cmd_check)

    p_sim = sub.add_parser(
        "simulate", help="Run a tool call through the hooks and show which block it.")
    p_sim.add_argument("--settings", default=None,
                       help="Settings file (default: .claude/settings.json, "
                       "then ~/.claude/settings.json).")
    p_sim.add_argument("--event", required=True, help="Hook event, e.g. PreToolUse.")
    p_sim.add_argument("--tool", required=True, help="Tool name, e.g. Bash.")
    p_sim.add_argument("--input", default=None,
                       help="Tool input as a JSON object, e.g. '{\"command\": \"ls\"}'.")
    p_sim.add_argument("--input-file", default=None, help="File holding the tool input JSON.")
    p_sim.add_argument("--no-run", action="store_true",
                       help="Only report which hooks match; do not run them.")
    p_sim.add_argument("--allow-event", action="append", default=[],
                       help="Whitelist an event name newer than the verified list.")
    p_sim.add_argument("--json", action="store_true", help="Print the report as JSON.")
    p_sim.set_defaults(func=cmd_simulate)

    p_doc = sub.add_parser(
        "doctor", help="Diagnose one hook layer by layer: loaded, event, matcher, handler. "
        "Runs the hook command unless --no-run is given.")
    p_doc.add_argument("--settings", default=None,
                       help="Settings file (default: .claude/settings.json, "
                       "then ~/.claude/settings.json).")
    p_doc.add_argument("--event", required=True, help="Hook event, e.g. PreToolUse.")
    p_doc.add_argument("--matcher", default=None, help="Matcher group to diagnose, e.g. Bash.")
    p_doc.add_argument("--tool", default=None, help="Tool name to test the matcher against.")
    p_doc.add_argument("--input", default=None,
                       help="Tool input as a JSON object for the handler layer.")
    p_doc.add_argument("--input-file", default=None, help="File holding the tool input JSON.")
    p_doc.add_argument("--no-run", action="store_true",
                       help="Skip the handler layer (do not run the hook).")
    p_doc.add_argument("--allow-event", action="append", default=[],
                       help="Whitelist an event name newer than the verified list.")
    p_doc.add_argument("--json", action="store_true", help="Print the report as JSON.")
    p_doc.set_defaults(func=cmd_doctor)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    # `check` takes the settings file positionally or with --settings.
    if args.command == "check":
        args.settings = args.settings_opt or args.settings
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
