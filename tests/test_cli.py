"""End-to-end CLI tests: run the real entry points from a shell.

Both entry points are exercised: ``python -m hook_doctor`` and the
``hook-doctor`` wrapper (invoked via the Python interpreter, so the tests
work on any checkout regardless of the executable bit).
"""

import json
import os
import subprocess
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(REPO, "examples", "demo-settings.json")
BROKEN = os.path.join(REPO, "examples", "broken-settings.json")


def _run(argv, cwd=None):
    return subprocess.run(argv, capture_output=True, text=True,
                          cwd=cwd or REPO, timeout=30)


class TestCliModule(unittest.TestCase):
    def _cli(self, *args):
        return _run([sys.executable, "-m", "hook_doctor"] + list(args))

    def test_help(self):
        proc = self._cli("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("check", proc.stdout)

    def test_version(self):
        proc = self._cli("--version")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("hook-doctor", proc.stdout)

    def test_check_demo_passes(self):
        proc = self._cli("check", DEMO)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS", proc.stdout)

    def test_check_demo_json(self):
        proc = self._cli("check", DEMO, "--json")
        self.assertEqual(proc.returncode, 0)
        report = json.loads(proc.stdout)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["hooks_checked"], 2)

    def test_check_broken_fails(self):
        proc = self._cli("check", BROKEN)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("FAIL", proc.stdout)
        self.assertIn("array", proc.stdout)

    def test_check_missing_file(self):
        proc = self._cli("check", os.path.join(REPO, "no-such-file.json"))
        self.assertEqual(proc.returncode, 2)

    def test_simulate_blocked(self):
        proc = self._cli("simulate", "--event", "PreToolUse", "--tool", "Bash",
                         "--input", '{"command": "rm -rf /"}',
                         "--settings", DEMO)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("BLOCKED", proc.stdout)

    def test_simulate_allowed(self):
        proc = self._cli("simulate", "--event", "PreToolUse", "--tool", "Bash",
                         "--input", '{"command": "ls -la"}',
                         "--settings", DEMO)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("ALLOWED", proc.stdout)

    def test_simulate_no_match(self):
        proc = self._cli("simulate", "--event", "PreToolUse", "--tool", "Task",
                         "--input", '{}', "--settings", DEMO)
        self.assertEqual(proc.returncode, 3)
        self.assertIn("No hook matches", proc.stdout)

    def test_simulate_no_run(self):
        proc = self._cli("simulate", "--event", "PreToolUse", "--tool", "Bash",
                         "--input", '{"command": "rm -rf /"}',
                         "--settings", DEMO, "--no-run")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Dry run", proc.stdout)

    def test_simulate_json(self):
        proc = self._cli("simulate", "--event", "PreToolUse", "--tool", "Bash",
                         "--input", '{"command": "rm -rf /"}',
                         "--settings", DEMO, "--json")
        self.assertEqual(proc.returncode, 2)
        report = json.loads(proc.stdout)
        self.assertEqual(report["overall"], "blocked")

    def test_simulate_invalid_input_json(self):
        proc = self._cli("simulate", "--event", "PreToolUse", "--tool", "Bash",
                         "--input", '{not json', "--settings", DEMO)
        self.assertEqual(proc.returncode, 2)

    def test_doctor_broken_fails_layer_1(self):
        proc = self._cli("doctor", "--event", "PreToolUse", "--matcher", "Bash",
                         "--tool", "Bash", "--settings", BROKEN)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("1. Loaded", proc.stdout)
        self.assertIn("FAIL", proc.stdout)

    def test_doctor_demo_passes(self):
        proc = self._cli("doctor", "--event", "PreToolUse", "--matcher", "Bash",
                         "--tool", "Bash", "--settings", DEMO)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS", proc.stdout)

    def test_doctor_warns_before_running_hooks(self):
        proc = self._cli("doctor", "--event", "PreToolUse", "--matcher", "Bash",
                         "--tool", "Bash", "--settings", DEMO)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("runs your hook command for real", proc.stdout)

    def test_doctor_no_run_says_handler_skipped(self):
        proc = self._cli("doctor", "--event", "PreToolUse", "--matcher", "Bash",
                         "--tool", "Bash", "--settings", DEMO, "--no-run")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Handler layer was skipped", proc.stdout)

    def test_doctor_not_found(self):
        proc = self._cli("doctor", "--event", "Stop", "--settings", DEMO)
        self.assertEqual(proc.returncode, 3)
        self.assertIn("NOT FOUND", proc.stdout)

    def test_doctor_json(self):
        proc = self._cli("doctor", "--event", "PreToolUse", "--matcher", "Bash",
                         "--tool", "Bash", "--settings", DEMO, "--json")
        self.assertEqual(proc.returncode, 0)
        report = json.loads(proc.stdout)
        self.assertEqual(report["overall"], "pass")


class TestCliWrapper(unittest.TestCase):
    def test_wrapper_check_demo(self):
        proc = _run([sys.executable, os.path.join(REPO, "hook-doctor"),
                     "check", DEMO])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS", proc.stdout)

    def test_wrapper_simulate_blocked(self):
        proc = _run([sys.executable, os.path.join(REPO, "hook-doctor"),
                     "simulate", "--event", "PreToolUse", "--tool", "Bash",
                     "--input", '{"command": "git push --force"}',
                     "--settings", DEMO])
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("BLOCKED", proc.stdout)


if __name__ == "__main__":
    unittest.main()
