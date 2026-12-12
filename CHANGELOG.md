# Changelog

## 1.0.1 — 2026-12-12
- Repo Standard v2 upgrade: hero visual, one-command demo (`sh examples/demo.sh`),
  before/after on the first screen, Troubleshooting table, cross-links to sibling
  Claude Code diagnosers, issue templates, CONTRIBUTING, and CI running the test
  suite plus the demo. No tool behaviour changed.

## 1.0.0 — 2026-11-30
- `check`, `simulate`, and `doctor` commands: validate a Claude Code settings
  file, run a tool call through its hooks, and diagnose one hook layer by layer
  (Loaded, Event, Matcher, Handler). `--json` on every command, documented exit
  codes, 104 tests, Python 3.9+ standard library only.
