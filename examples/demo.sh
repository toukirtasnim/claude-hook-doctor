#!/bin/sh
# Demo: see hook-doctor work in under a minute, no real settings needed.
# Run from the repo root: sh examples/demo.sh
#
# Note: the simulate step exits 2 on purpose -- exit 2 means a hook blocks
# the tool call. The doctor step also exits 2 -- a layer failed. Both are
# the expected demo results, not failures of the demo.
cd "$(dirname "$0")/.."
echo "== Check the demo settings file (expect PASS, exit 0) =="
python3 hook-doctor check examples/demo-settings.json
echo "exit code: $?"
echo
echo "== Simulate a destructive command (expect BLOCKED, exit 2) =="
python3 hook-doctor simulate --event PreToolUse --tool Bash \
  --input '{"command": "rm -rf /"}' --settings examples/demo-settings.json
echo "exit code: $?"
echo
echo "== Diagnose the broken settings file (expect FAIL at Loaded, exit 2) =="
python3 hook-doctor doctor --event PreToolUse --matcher Bash --tool Bash \
  --settings examples/broken-settings.json
echo "exit code: $?"
