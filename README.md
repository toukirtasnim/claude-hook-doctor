# Claude Code hook not firing?

Your Claude Code hook doesn't fire, and nothing tells you why. This tool finds the exact layer that fails — loaded, event, matcher (the pattern that picks which tool the hook applies to), or handler — and tells you the fix. Offline, Python only, no dependencies.

[![tests](https://github.com/toukirtasnim/claude-hook-doctor/actions/workflows/test.yml/badge.svg)](https://github.com/toukirtasnim/claude-hook-doctor/actions/workflows/test.yml)

![hook-doctor example: a matcher written as an array fails the Loaded layer, a destructive rm command is BLOCKED by JSON deny, ls is ALLOWED, and the demo settings file passes](assets/claude-hook-doctor.svg)

**Before:** your hook silently never fires, and you rewrite a script that never ran.
**After:** one command names the failing layer — Loaded, Event, Matcher, or Handler — and prints the exact fix.

When a hook "doesn't fire", four different failures share the name: Claude Code never loaded it, the event never happened, the matcher didn't match, or the handler ran but its answer never reached Claude.

`hook-doctor` checks those layers in order, so you stop rewriting a script that never ran.

## Install

Python 3.9 or newer. No dependencies, nothing to install. On Windows, use `py -3` (or `python`) in place of `python3` in the commands below.

```bash
git clone https://github.com/toukirtasnim/claude-hook-doctor.git
cd claude-hook-doctor
python3 hook-doctor check examples/demo-settings.json
```

## Quickstart — find a broken hook in 30 seconds

Fastest proof it works — the shipped demo (a passing check, a blocked destructive command, and a broken file diagnosed):

```bash
sh examples/demo.sh
```

Check a settings file. This is the demo file shipped in the repo, and it passes:

```bash
python3 hook-doctor check examples/demo-settings.json
```

```
OK: examples/demo-settings.json — 2 hook(s), no problems found.
Verdict: PASS
```

Run a tool call through the hooks and see which ones block it. `PreToolUse` is the event that fires before Claude Code runs a tool — the hook that can stop a command before it runs. A hook can block by exiting 2, or by printing a JSON answer that says `deny` — that is what "JSON deny" means in the output below. This one is blocked:

```bash
python3 hook-doctor simulate --event PreToolUse --tool Bash \
  --input '{"command": "rm -rf /"}' --settings examples/demo-settings.json
```

```
Simulating PreToolUse on tool "Bash" (settings: examples/demo-settings.json)
Note: hook commands run for real unless --no-run is given. Only simulate hooks you have read.

- hooks.PreToolUse[0].hooks[0] (python3 examples/hooks/block-destructive.py)
  exit 0 -> BLOCKED: Hook answered with a JSON deny for PreToolUse.
  Blocked by block-destructive.py: recursive delete (rm -r / -rf). That command is destructive; run it yourself if you really mean it.

Overall: BLOCKED — At least one hook blocks this tool call.
```

Add `--no-run` to see which hooks match without running them.

A safe command is allowed:

```bash
python3 hook-doctor simulate --event PreToolUse --tool Bash \
  --input '{"command": "ls -la"}' --settings examples/demo-settings.json
```

```
Simulating PreToolUse on tool "Bash" (settings: examples/demo-settings.json)
Note: hook commands run for real unless --no-run is given. Only simulate hooks you have read.

- hooks.PreToolUse[0].hooks[0] (python3 examples/hooks/block-destructive.py)
  exit 0 -> ALLOWED: Hook exited 0 with no objection.
  Exit 0 does not approve the tool call: the normal permission flow still applies.

Overall: ALLOWED — No hook blocks this tool call.
```

Diagnose one hook, layer by layer. This is the broken file shipped in the repo — its matcher, the pattern that picks which tool the hook applies to, is an array, which stops the whole file's hooks loading:

```bash
python3 hook-doctor doctor --event PreToolUse --matcher Bash --tool Bash \
  --settings examples/broken-settings.json
```

```
Diagnosing hook for event "PreToolUse" with matcher "Bash" (settings: examples/broken-settings.json)
Note: the handler layer runs your hook command for real. Only diagnose hooks you have read; pass --no-run to skip running it.

[FAIL] 1. Loaded
       "matcher" must be a string, not list. A matcher written as an array stops the whole file's hooks loading.
       Fix: Write the matcher as one string, e.g. "matcher": "Bash" or "matcher": "Edit|Write".

Overall: FAIL — fix the failing layer above, then re-run this command.
```

## Check your own hooks

Point it at your real settings file:

```bash
python3 hook-doctor check ~/.claude/settings.json
python3 hook-doctor check .claude/settings.json
```

With no path, `check` looks in `.claude/settings.json` first, then `~/.claude/settings.json`.

## The three commands

| Command | What it does |
| --- | --- |
| `hook-doctor check [settings.json]` | Validate a whole settings file: JSON, event names, matcher shape, hook commands exist and are executable, timeouts, secrets in commands. |
| `hook-doctor simulate --event E --tool T --input '{...}'` | Run one tool call through the hooks: which match, what each answers, and whether the call is blocked. `--no-run` only reports matches, without executing anything. |
| `hook-doctor doctor --event E [--matcher M] [--tool T]` | Diagnose one hook in order: 1. Loaded, 2. Event, 3. Matcher, 4. Handler. Prints the first failing layer and the exact fix. `--no-run` skips the Handler layer and still reports PASS — re-run without it to check the handler. |

Add `--json` to any command for machine-readable output.

## The four layers

1. **Loaded** — Is the file valid strict JSON? Is the hook under the `"hooks"` key of a settings file (not `~/.claude.json`, which holds app state)? Is the matcher a string, not an array? A `//` comment or trailing comma breaks the whole file.
2. **Event** — Is the event name one Claude Code knows? A misspelt event (`PretoolUse`) costs only that entry. The tool knows all 34 events, verified against the published guides on 2026-11-30, and suggests the right spelling. Newer events can be whitelisted with `--allow-event <name>`.
3. **Matcher** — Does the matcher match the tool that runs? Matchers are case-sensitive regular expressions on the tool name: `"Bash"` matches the Bash tool, `"Edit|Write"` matches file writes.
4. **Handler** — Does the hook command run, and does its answer reach Claude? Exit 2 blocks (on events that can block); exit 1 is a non-blocking error and the action goes ahead; exit 0 is no objection, not approval. A JSON answer can also deny a `PreToolUse` call, and decide a `PermissionRequest`.

## Exit codes

`check`: 0 = all hooks pass, 1 = warnings only, 2 = a hook fails.
`simulate`: 0 = no hook blocks the call, 1 = a hook errored, 2 = a hook blocks it, 3 = no hook matches it.
`doctor`: 0 = every layer passes, 2 = a layer fails, 3 = the hook is not in the file.

All three commands also exit 2 when no settings file is found, the settings file is missing or not valid JSON, or `--input` / `--input-file` is not valid JSON.

## What it catches

- Settings file with a trailing comma or `//` comment (strict JSON, whole file fails to load)
- Hooks put in `~/.claude.json` instead of `~/.claude/settings.json`
- Matcher written as an array (stops the whole file's hooks loading)
- Misspelt event name, with a did-you-mean suggestion
- Matcher that matches no tool (wrong case, wrong tool name)
- Hook command that is not installed or not executable
- Hook that exits 1 when it meant to block (exit 1 never blocks anything)
- Hook that prints invalid JSON (starting with `{`) when it meant to answer with JSON
- `disableAllHooks: true` switching every hook off
- A secret pasted into a hook command (hooks run with your full permissions)
- A hook that times out

## Troubleshooting

Problems with the tool itself, not your hooks:

| Symptom | Cause | Fix |
|---|---|---|
| `python3: command not found` (Windows) | Windows installs Python as `py` / `python` | Use `py -3 hook-doctor ...` in place of `python3 hook-doctor ...` |
| Exit 2, no settings file found | `check` with no path looks in `.claude/settings.json`, then `~/.claude/settings.json`, and found neither | Pass the path explicitly: `python3 hook-doctor check ~/.claude/settings.json` |
| Exit 2, settings file is not valid JSON | A `//` comment or trailing comma — settings must be strict JSON | Fix the JSON at the line the error names; one bad character stops the whole file's hooks loading |
| `simulate` / `doctor` seems to run your hook | It does — that is how it sees the real answer | Add `--no-run` to only report which hooks match, without executing anything |
| `doctor` says PASS but the hook still doesn't fire in Claude Code | The hook is fine; the session isn't seeing it | Run `/hooks` in Claude Code to confirm it loaded, then start a session with `claude --debug-file /tmp/claude.log` |
| Unknown event name for a newer Claude Code | The event list was verified on 2026-11-30 | Whitelist it with `--allow-event <name>` |

## FAQ

**Why doesn't my hook fire?**
Run `hook-doctor doctor --event <your event> --matcher <your matcher> --tool <the tool> --settings <your settings file>`. It checks the four layers in order and names the first one that fails. Before changing anything, also run `/hooks` inside Claude Code: a hook it doesn't list was never loaded.

**Where do hooks go?**
Under the `"hooks"` key in `~/.claude/settings.json` (all projects), `.claude/settings.json` (one project, shared) or `.claude/settings.local.json` (one project, private). There is no standalone hooks file, and `~/.claude.json` is ignored for hooks.

**What does exit code 2 mean?**
Exit 2 blocks the action on 17 events: `PreToolUse`, `UserPromptSubmit`, `UserPromptExpansion`, `PreSkillShellCommand`, `PostToolBatch`, `SubagentStop`, `TaskCreated`, `TaskCompleted`, `Stop`, `TeammateIdle`, `ConfigChange`, `WorktreeCreate`, `WorktreeRemove`, `PreCompact`, `PreModelSwitch`, `Elicitation` and `ElicitationResult`. On other events it is an error and the action goes ahead. Two exceptions: on `WorktreeCreate` and `WorktreeRemove` any non-zero exit blocks, and `PermissionRequest` decides via JSON only — this tool treats a JSON deny as blocking on `PreToolUse` and `PermissionRequest`.

**Why does my hook exit 1 and nothing gets blocked?**
Exit 1 is a non-blocking error by design: the action goes ahead. A hook that enforces a rule must exit 2, or — on `PreToolUse` and `PermissionRequest` — answer with JSON (`hookSpecificOutput` with `permissionDecision: "deny"`):

```json
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "why this is blocked"}}
```

**Does exit 0 approve the tool call?**
No. Exit 0 means "no objection" — the normal permission flow still applies.

**What is a matcher?**
A regular expression matched against the tool name. `"Bash"` fires on shell commands, `"Edit|Write"` on file writes, and no matcher fires on every occurrence of the event. It is case-sensitive: `"bash"` matches nothing.

**Can it fix my hooks?**
No. It diagnoses and tells you the exact fix; you edit the settings file. It never writes to your settings.

**Does it send anything anywhere?**
No. It runs locally and offline. `simulate` and `doctor` do run your hook commands, exactly as Claude Code would — only simulate hooks you have read, or pass `--no-run` to skip execution.

**Why does `doctor` say PASS but the hook still doesn't fire in Claude Code?**
The hook is fine; the session isn't seeing it. Run `/hooks` in Claude Code to confirm it loaded, then start a session with `claude --debug-file /tmp/claude.log` to see which hooks are considered for each tool call.

## What it does NOT do

- It does not install hooks, write settings files, or run Claude Code.
- It does not check prompt or agent hooks by running them — it reports them and tells you to check by hand.
- It does not sandbox your hooks: `simulate` and `doctor` run hook commands for real (use `--no-run` to skip that).
- It does not know hook events added after the list was verified on 2026-11-30. Unknown events fail with a suggestion; whitelist a newer one with `--allow-event`.
- It is a seatbelt, not a sandbox: a hook that allows a command does not make the command safe.

## How the facts were checked

Hook behaviour in this README and in the tool's messages comes from Anthropic's official hooks reference, hooks guide and permissions pages, as summarised in independent guides checked on 2026-11-30 — the hooks guides at [terminalblog.com](https://terminalblog.com/blog/claude-code-hooks-guide-examples-setup/) and [scriptxeno.github.io](https://scriptxeno.github.io/posts/claude-code-hooks-examples/), and the hook-debugging guides at [noteheld.com](https://noteheld.com/guides/claude-code-hooks-not-firing), [editz.pro](https://editz.pro/blog/debug-claude-code-hooks) and [dev.to](https://dev.to/agentislandpro/why-your-claude-code-hook-isnt-running-2i76). The demo hook's deny rules were run against every command listed in the tests before this README was written.

## Tests

Standard library only — no test framework to install:

```bash
python3 -m unittest discover -s tests -v
```

104 tests, all passing on Python 3.12. The suite covers every exit code, every layer of `doctor`, every matcher rule, and the demo hook's deny rules. Tests invoke the `hook-doctor` wrapper through the Python interpreter, so they work on any checkout regardless of the executable bit.

## More from this series

Other Claude Code diagnosers by the same author — each takes one exact error
message and returns the failing layer and the fix:

- [claude-mcp-failed-to-connect](https://github.com/toukirtasnim/claude-mcp-failed-to-connect) — MCP server says "Failed to connect": which of the six layers broke, and the exact fix command.
- [claude-prompt-too-long](https://github.com/toukirtasnim/claude-prompt-too-long) — "Prompt is too long": which of the 8 variants you hit, and what filled the context window.
- [claude-skill-doctor](https://github.com/toukirtasnim/claude-skill-doctor) — a Claude skill that won't trigger or load, diagnosed layer by layer.
- [claude-unknown-skill](https://github.com/toukirtasnim/claude-unknown-skill) — "Unknown skill" errors: why Claude Code can't see the skill you installed.

## License

MIT. See [LICENSE](LICENSE).
