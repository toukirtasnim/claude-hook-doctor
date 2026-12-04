"""Tests for hook_doctor.simulate."""

import os
import sys
import unittest

from hook_doctor.simulate import (
    build_event_input,
    find_matches,
    interpret,
    matcher_matches,
    run_hook,
    simulate,
)

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "hooks")


def _hook(command):
    return {
        "event": "PreToolUse",
        "matcher": "Bash",
        "group_index": 0,
        "hook_index": 0,
        "type": "command",
        "command": command,
        "timeout": None,
        "location": "hooks.PreToolUse[0].hooks[0]",
    }


def _script(name):
    return "sh %s" % os.path.join(FIXTURES, name)


class TestMatcher(unittest.TestCase):
    def test_no_matcher_matches_everything(self):
        self.assertTrue(matcher_matches(None, "Bash"))
        self.assertTrue(matcher_matches(None, "Anything"))

    def test_exact_match(self):
        self.assertTrue(matcher_matches("Bash", "Bash"))
        self.assertFalse(matcher_matches("Bash", "Read"))

    def test_alternation(self):
        self.assertTrue(matcher_matches("Edit|Write", "Write"))
        self.assertTrue(matcher_matches("Edit|Write", "Edit"))
        self.assertFalse(matcher_matches("Edit|Write", "Bash"))

    def test_matcher_is_case_sensitive(self):
        self.assertFalse(matcher_matches("bash", "Bash"))
        self.assertFalse(matcher_matches("BASH", "Bash"))

    def test_invalid_regex_never_matches(self):
        self.assertFalse(matcher_matches("Bash(", "Bash"))

    def test_find_matches_filters_event_and_tool(self):
        hooks = [_hook("true"),
                 dict(_hook("true"), event="PostToolUse"),
                 dict(_hook("true"), matcher="Read")]
        self.assertEqual(len(find_matches(hooks, "PreToolUse", "Bash")), 1)
        self.assertEqual(len(find_matches(hooks, "PreToolUse", "Read")), 1)
        self.assertEqual(len(find_matches(hooks, "Stop", "Bash")), 0)


class TestRunAndInterpret(unittest.TestCase):
    def test_build_event_input(self):
        payload = build_event_input("PreToolUse", "Bash", {"command": "ls"})
        self.assertEqual(payload["hook_event_name"], "PreToolUse")
        self.assertEqual(payload["tool_name"], "Bash")
        self.assertEqual(payload["tool_input"], {"command": "ls"})
        self.assertIn("cwd", payload)

    def test_allow_exit_0(self):
        run = run_hook(_script("allow.sh"), build_event_input("PreToolUse", "Bash", {}), 10)
        verdict = interpret("PreToolUse", run)
        self.assertEqual(verdict["decision"], "allowed")

    def test_block_exit_2_on_pretooluse(self):
        run = run_hook(_script("block.sh"), build_event_input("PreToolUse", "Bash", {}), 10)
        verdict = interpret("PreToolUse", run)
        self.assertEqual(verdict["decision"], "blocked")

    def test_exit_2_does_not_block_posttooluse(self):
        run = run_hook(_script("block.sh"), build_event_input("PostToolUse", "Edit", {}), 10)
        verdict = interpret("PostToolUse", run)
        self.assertEqual(verdict["decision"], "error")
        self.assertIn("does not block", verdict["reason"])

    def test_exit_1_never_blocks(self):
        run = run_hook(_script("error.sh"), build_event_input("PreToolUse", "Bash", {}), 10)
        verdict = interpret("PreToolUse", run)
        self.assertEqual(verdict["decision"], "error")
        self.assertIn("goes ahead", verdict["reason"])

    def test_json_deny_blocks_pretooluse(self):
        run = run_hook(_script("json-deny.sh"), build_event_input("PreToolUse", "Bash", {}), 10)
        verdict = interpret("PreToolUse", run)
        self.assertEqual(verdict["decision"], "blocked")

    def test_json_deny_ignored_on_other_event(self):
        run = run_hook(_script("json-deny.sh"), build_event_input("PostToolUse", "Edit", {}), 10)
        verdict = interpret("PostToolUse", run)
        self.assertEqual(verdict["decision"], "allowed")

    def test_json_deny_blocks_permission_request(self):
        # PermissionRequest decides via JSON only: a JSON deny blocks it.
        run = run_hook(_script("json-deny.sh"),
                       build_event_input("PermissionRequest", "Bash", {}), 10)
        verdict = interpret("PermissionRequest", run)
        self.assertEqual(verdict["decision"], "blocked")

    def test_json_deny_ignored_on_user_prompt_submit(self):
        run = run_hook(_script("json-deny.sh"),
                       build_event_input("UserPromptSubmit", "Bash", {}), 10)
        verdict = interpret("UserPromptSubmit", run)
        self.assertEqual(verdict["decision"], "allowed")

    def test_exit_1_blocks_on_worktree_create(self):
        # WorktreeCreate blocks on ANY non-zero exit, not just exit 2.
        run = run_hook(_script("error.sh"),
                       build_event_input("WorktreeCreate", "Bash", {}), 10)
        verdict = interpret("WorktreeCreate", run)
        self.assertEqual(verdict["decision"], "blocked")

    def test_exit_2_blocks_on_subagent_stop(self):
        run = run_hook(_script("block.sh"),
                       build_event_input("SubagentStop", "Bash", {}), 10)
        verdict = interpret("SubagentStop", run)
        self.assertEqual(verdict["decision"], "blocked")

    def test_exit_2_blocks_on_precompact(self):
        run = run_hook(_script("block.sh"),
                       build_event_input("PreCompact", "Bash", {}), 10)
        verdict = interpret("PreCompact", run)
        self.assertEqual(verdict["decision"], "blocked")

    def test_invalid_json_stdout_is_error(self):
        run = run_hook(_script("bad-json.sh"), build_event_input("PreToolUse", "Bash", {}), 10)
        verdict = interpret("PreToolUse", run)
        self.assertEqual(verdict["decision"], "error")

    def test_timeout_is_error(self):
        run = run_hook(_script("slow.sh"), build_event_input("PreToolUse", "Bash", {}), 1)
        self.assertTrue(run.timed_out)
        verdict = interpret("PreToolUse", run)
        self.assertEqual(verdict["decision"], "error")

    def test_hook_receives_tool_call_on_stdin(self):
        cmd = "%s %s" % (sys.executable, os.path.join(FIXTURES, "echo-stdin.py"))
        run = run_hook(cmd, build_event_input("PreToolUse", "Bash", {"command": "ls -la"}), 10)
        self.assertEqual(run.exit_code, 0)
        self.assertIn("ls -la", run.stdout)

    def test_bom_tolerant_json_deny(self):
        # A pipe from PowerShell can put a BOM in front of the JSON.
        payload = build_event_input("PreToolUse", "Bash", {})
        run = run_hook(_script("json-deny.sh"), payload, 10)
        self.assertEqual(interpret("PreToolUse", run)["decision"], "blocked")


class TestSimulate(unittest.TestCase):
    def test_blocked_overall(self):
        report = simulate([_hook(_script("block.sh"))], "PreToolUse", "Bash",
                          {"command": "rm -rf /"})
        self.assertEqual(report["overall"], "blocked")

    def test_allowed_overall(self):
        report = simulate([_hook(_script("allow.sh"))], "PreToolUse", "Bash", {})
        self.assertEqual(report["overall"], "allowed")

    def test_error_overall_when_hook_errors(self):
        report = simulate([_hook(_script("error.sh"))], "PreToolUse", "Bash", {})
        self.assertEqual(report["overall"], "error")

    def test_no_match(self):
        report = simulate([_hook(_script("allow.sh"))], "PreToolUse", "Read", {})
        self.assertEqual(report["overall"], "no-match")
        self.assertEqual(report["hooks"], [])

    def test_no_run_does_not_execute(self):
        report = simulate([_hook(_script("block.sh"))], "PreToolUse", "Bash",
                          {}, run=False)
        self.assertEqual(report["overall"], "allowed")
        self.assertIsNone(report["hooks"][0]["exit_code"])

    def test_blocked_wins_over_error(self):
        hooks = [_hook(_script("error.sh")), _hook(_script("block.sh"))]
        report = simulate(hooks, "PreToolUse", "Bash", {})
        self.assertEqual(report["overall"], "blocked")

    def test_non_command_hook_reports_error(self):
        hook = dict(_hook("true"), type="prompt")
        report = simulate([hook], "PreToolUse", "Bash", {})
        self.assertEqual(report["overall"], "error")


if __name__ == "__main__":
    unittest.main()
