# Release Checklist — claude-hook-doctor (Day 5, 2026-12-01)

Status: **READY — awaiting Toukir's explicit approval. NOT published. No repo created, no push made.**

## Repo

- **Name:** `claude-hook-doctor`
- **Description:** Find out why your Claude Code hook is not firing — checks loading, event, matcher and handler in order, then tells you the exact fix. Offline Python CLI.
- **Visibility:** public, MIT license
- **Local dir:** `~/workspace/github-engine/repos/claude-hook-doctor/`
- **Local git:** 3 commits on `main` (`df135eb`, `ddef050`, `a48358f`); working tree clean
- **Live URL:** not created yet — `https://github.com/toukirtasnim/claude-hook-doctor` will resolve after approval + publish

## Topics (10)

claude-code, claude-code-hooks, hooks, debugging, developer-tools, cli, python, ai-agents, troubleshooting, automation

## What it is

Offline Python-stdlib CLI (Python 3.9+, no dependencies) that diagnoses why a Claude Code hook does not fire. Three commands: `check` (validate a settings file), `simulate` (run a tool call through the hooks; BLOCKED / ALLOWED / ERROR), `doctor` (layer-by-layer: 1. Loaded, 2. Event, 3. Matcher, 4. Handler — first failing layer + exact fix). Knows all 34 hook events with correct blocking semantics (17 events block on exit 2; WorktreeCreate/WorktreeRemove block on any non-zero exit; PermissionRequest decides via JSON only). Ships a demo guard hook that blocks destructive shell commands.

## Demand evidence + gap

- Hooks guides updated Dec 1 / Nov 30, 2026 (terminalblog, scriptxeno — 34 events as of Nov 2026); four separate "why won't my hook fire" debugging guides in the last ~6 weeks (noteheld, editz.pro, dev.to).
- GitHub search for hook-debug/diagnose tools returned **0 repos**.
- Existing: `yurukusa/cc-safe-setup` installs guard hooks (does not diagnose); `pdugan20/claudelint` (16 stars) statically lints whole Claude Code projects (does not simulate a tool call or name the failing layer).
- Search phrase: "Claude Code hook not firing". Urgency 9/10.

## Files (28 to push)

```
.gitignore
LICENSE (MIT, © 2026 Toukir Tasnim Chowdhury)
QA/release-checklist.md (this file)
README.md
examples/broken-settings.json
examples/demo-settings.json
examples/hooks/block-destructive.py
hook-doctor (wrapper; invoke via python3 — see note below)
hook_doctor/__init__.py
hook_doctor/__main__.py
hook_doctor/cli.py
hook_doctor/doctor.py
hook_doctor/events.py
hook_doctor/settings.py
hook_doctor/simulate.py
tests/fixtures/hooks/allow.sh
tests/fixtures/hooks/bad-json.sh
tests/fixtures/hooks/block.sh
tests/fixtures/hooks/echo-stdin.py
tests/fixtures/hooks/error.sh
tests/fixtures/hooks/json-deny.sh
tests/fixtures/hooks/slow.sh
tests/test_block_destructive.py
tests/test_cli.py
tests/test_doctor.py
tests/test_events.py
tests/test_settings.py
tests/test_simulate.py
```

Note (Day 3 lesson applied): tests invoke the `hook-doctor` wrapper through the Python interpreter, so they pass even if a checkout loses the executable bit. Git does preserve the bit (`hook-doctor` is tracked as 100755).

## QA record — all 7 checks PASS (after one fix round)

One fix round was needed and used: the first Security & Fact grade was FAIL (5 defects, all real) and Consistency/Readability were FAIL (8 items). All were fixed and re-graded PASS (see below). No threshold was lowered.

1. **Code QA — PASS.** Independent agent, fresh real clone: `python3 -m unittest discover -s tests -v` → **104 tests, OK** (first pass 95/95; +9 tests added in the fix round). All 4 README quickstart commands verbatim with correct exit codes. Stdlib-only imports, py_compile clean, no 3.9-incompatible syntax, both entry points work. Clean-clone install ≈ 4.4 s (clone 0.08 s + tests ~4.3 s), under the 2-min bar.
2. **Security & Fact Checker — PASS (re-grade).** No secrets (the one grep hit is a clearly-fake test value `sk-ant-…abcdefghij1234567890` proving the detector fires). All README claims verified live; demo hook deny rules run against 12 commands. First grade FAIL found: SubagentStop/PreCompact exit-2 blocking missed, 14-event subset, false git exec-bit claim, `doctor` missing execution warning, `claude --debug hooks` inaccuracy — all fixed and re-verified with fresh runs, including negative controls (exit-2 hook on PermissionRequest correctly does NOT block; JSON deny on PostToolUse correctly ignored).
3. **Consistency Checker — PASS (re-grade).** All 4 quickstart output blocks byte-identical to real runs (programmatic diff). Exit codes on all paths verified, including the edge cases the first grade found: exit 2 also on missing/invalid settings and invalid `--input` (now documented in README); `doctor --no-run` now reports the Handler layer as skipped, not "every layer passes"; JSON deny now modelled on PermissionRequest as well as PreToolUse (code fix, not just README).
4. **Readability Checker — PASS (re-grade).** 30-second test passes; install copy-pasteable; no paragraph over 3 lines in quickstart; zero AI clichés. First grade found 4 jargon-first-use defects (`PreToolUse`, `matcher`, `JSON deny`, `hookSpecificOutput` unexplained at first use) — all fixed with plain-English glosses and a full deny-JSON example.
5. **Usefulness — 97/100 (pass ≥ 90).** Relevance 24/25, Originality 19/20, Usefulness 24/25, Working code 20/20, README clarity 10/10. A user gets the failing layer + exact fix in seconds; first value in under 5 minutes from a fresh clone.
6. **Repo Polish + Discoverability — PASS.** MIT LICENSE, .gitignore, clean structure, no TODO/placeholder/broken link, name / H1 / description match the search phrase "Claude Code hook not firing", 10 real search-term topics, README has install, quickstart, real example output, FAQ, what-it-does-NOT-do.
7. **UAT — PASS (coordinator verification).** The independent UAT subagent was blocked by a runtime execution-risk flag right after cloning (it ran nothing and returned no verdict). The coordinator then ran the full UAT flow from a fresh clone following the README exactly: clone OK; `--help` works for tool + all 3 subcommands; empty settings `{}` → clear warning, exit 1; missing file → clear error, exit 2; `simulate` no-match (`--tool Task`) → exit 3; `doctor` for an event with no hooks → NOT FOUND, exit 3; `--json` valid on check and simulate; quickstart verbatim; total first-time flow ~1 s. Two nits found and fixed: empty-settings verdict line now reads "no hooks are configured, so there is nothing to check"; `doctor --no-run` wording fixed (see Consistency C4).

## Perfection passes (after all QA checks)

1. **Trust & truth** — Fixed README L110 grammar ("deny a `PreToolUse` call, and decide a `PermissionRequest`"). Verified: event table re-checked against the scriptxeno guide's full 34-event table (checked against the official hooks reference Nov 30, 2026); every README claim re-verified by the Security re-grade with live runs.
2. **Value in 5 min** — Added a `--no-run` pointer right after the first `simulate` example, so a cautious first-time user sees matches without running hooks. No other step was weak: clone → check demo → simulate takes ~1 s.
3. **Human voice** — Split the intro paragraph after "never reached Claude." so it reads as two short thoughts, not one long block.
4. **Fresh eyes** — Added a Windows note to Install ("use `py -3` (or `python`) in place of `python3`"), since the demo commands assume `python3` on PATH. Noted as a known limitation (not fixed in code): the demo hook command uses `python3`, so Windows users must adapt the demo settings path command.

## Test output (final fresh clone, 2026-12-01)

```
$ git clone -q . /tmp/hook-doctor-final
$ python3 -m unittest discover -s tests
Ran 104 tests in 3.488s
OK
```

## Clean-clone output (final fresh clone)

```
$ python3 hook-doctor check examples/demo-settings.json
OK: examples/demo-settings.json — 2 hook(s), no problems found.
Verdict: PASS   (exit 0)

$ python3 hook-doctor simulate --event PreToolUse --tool Bash --input '{"command": "rm -rf /"}' --settings examples/demo-settings.json
Overall: BLOCKED — At least one hook blocks this tool call.   (exit 2)

$ python3 hook-doctor simulate --event PreToolUse --tool Bash --input '{"command": "ls -la"}' --settings examples/demo-settings.json
Overall: ALLOWED — No hook blocks this tool call.   (exit 0)

$ python3 hook-doctor doctor --event PreToolUse --matcher Bash --tool Bash --settings examples/broken-settings.json
[FAIL] 1. Loaded — "matcher" must be a string, not list.
Overall: FAIL   (exit 2)
```

## Caveats (stated plainly)

- **UAT re-verdict rests on coordinator verification**, not an independent subagent: the independent UAT subagent was stopped by an execution-risk flag after cloning and ran nothing. The coordinator ran the complete UAT flow from a fresh clone (all steps, all exit codes above) and it passed.
- **Python 3.9+ is verified by static analysis only** (no `match`, no `X | Y` annotations, stdlib APIs predate 3.9); only Python 3.12.3 was available to execute. README says tests pass on Python 3.12.
- **README install URL does not resolve yet** (`https://github.com/toukirtasnim/claude-hook-doctor.git`) — it goes live when the repo is created after approval. Same pre-publish pattern as Days 1–4.
- **Known follow-up (not blocking):** the doctor subparser's own `--help` has no `description=` paragraph; execution is mentioned via the `--no-run` flag text and top-level help. Cosmetic only.
- **`claude-skill-budget-fit` (Day 4) is still unpublished and awaiting approval** — separate item, untouched by this run.

## Publish steps (only on Toukir's explicit approval in this run)

1. Create public repo `claude-hook-doctor` (empty, MIT) — GitHub App create may fail 403; create via browser if so, and add the repo to the App installation before pushing.
2. Push the 28 files from `~/workspace/github-engine/repos/claude-hook-doctor/` (main branch).
3. Set description + 10 topics above.
4. Verify live URL + clean-clone install (tests 104/104) and log in HISTORY.md.
5. Share on LinkedIn the same day as a SEPARATE post (own approval).
