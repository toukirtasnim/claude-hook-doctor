#!/usr/bin/env python3
"""Fixture hook: print the command it received on stdin, as JSON."""
import json
import sys

try:
    payload = json.loads(sys.stdin.read().lstrip("\ufeff"))
    command = payload.get("tool_input", {}).get("command", "")
except Exception:
    command = ""
print(json.dumps({"received_command": command}))
