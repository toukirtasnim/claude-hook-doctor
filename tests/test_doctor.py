"""Tests for hook_doctor.doctor (layer-by-layer diagnosis)."""

import json
import os
import tempfile
import unittest

from hook_doctor.doctor import diagnose

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "hooks")


def _script(name):
    return "sh %s" % os.path.join(FIXTURES, name)


def _layer(report, name):
    for layer in report["layers"]:
        if layer["layer"].startswith(name):
            return layer
    return None


class TestDoctor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _settings(self, data, name="settings.json"):
        path = os.path.join(self.tmp.name, name)
        text = data if isinstance(data, str) else json.dumps(data)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def _good(self, command=None):
        return {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": command or _script("allow.sh")}]}]}}

    def test_good_hook_all_layers_pass(self):
        report = diagnose(self._settings(self._good()), "PreToolUse",
                          matcher="Bash", tool="Bash")
        self.assertEqual(report["overall"], "pass")
        for layer in report["layers"]:
            self.assertEqual(layer["status"], "pass", layer)

    def test_blocking_hook_still_passes_layers(self):
        # A hook that blocks is working: the handler layer passes.
        report = diagnose(self._settings(self._good(_script("block.sh"))),
                          "PreToolUse", matcher="Bash", tool="Bash")
        self.assertEqual(report["overall"], "pass")

    def test_array_matcher_fails_layer_1(self):
        data = {"hooks": {"PreToolUse": [{"matcher": ["Bash"], "hooks": [
            {"type": "command", "command": "true"}]}]}}
        report = diagnose(self._settings(data), "PreToolUse",
                          matcher="Bash", tool="Bash")
        self.assertEqual(report["overall"], "fail")
        self.assertEqual(_layer(report, "1.")["status"], "fail")
        self.assertIn("array", _layer(report, "1.")["detail"])

    def test_event_not_in_file_is_not_found(self):
        report = diagnose(self._settings(self._good()), "Stop")
        self.assertEqual(report["overall"], "not-found")
        self.assertEqual(_layer(report, "1.")["status"], "fail")

    def test_unknown_event_fails_layer_2(self):
        data = {"hooks": {"PretoolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": "true"}]}]}}
        report = diagnose(self._settings(data), "PretoolUse")
        self.assertEqual(report["overall"], "fail")
        self.assertEqual(_layer(report, "2.")["status"], "fail")
        self.assertIn("PreToolUse", _layer(report, "2.")["detail"])

    def test_matcher_mismatch_fails_layer_3(self):
        report = diagnose(self._settings(self._good()), "PreToolUse",
                          matcher="Bash", tool="Read")
        self.assertEqual(report["overall"], "fail")
        self.assertEqual(_layer(report, "3.")["status"], "fail")

    def test_matcher_guess_without_tool(self):
        report = diagnose(self._settings(self._good()), "PreToolUse",
                          matcher="Bash")
        self.assertEqual(report["overall"], "pass")
        self.assertEqual(_layer(report, "3.")["status"], "pass")

    def test_matcher_matching_nothing_fails_layer_3(self):
        data = {"hooks": {"PreToolUse": [{"matcher": "ZzzNoTool", "hooks": [
            {"type": "command", "command": "true"}]}]}}
        report = diagnose(self._settings(data), "PreToolUse")
        self.assertEqual(report["overall"], "fail")
        self.assertEqual(_layer(report, "3.")["status"], "fail")

    def test_error_hook_fails_layer_4(self):
        report = diagnose(self._settings(self._good(_script("error.sh"))),
                          "PreToolUse", matcher="Bash", tool="Bash")
        self.assertEqual(report["overall"], "fail")
        self.assertEqual(_layer(report, "4.")["status"], "fail")

    def test_no_run_skips_layer_4(self):
        report = diagnose(self._settings(self._good(_script("error.sh"))),
                          "PreToolUse", matcher="Bash", tool="Bash", run=False)
        self.assertEqual(report["overall"], "pass")
        self.assertEqual(_layer(report, "4.")["status"], "skip")

    def test_missing_settings_file_fails_layer_1(self):
        report = diagnose(os.path.join(self.tmp.name, "nope.json"), "PreToolUse")
        self.assertEqual(report["overall"], "fail")
        self.assertEqual(_layer(report, "1.")["status"], "fail")

    def test_wrong_matcher_is_not_found(self):
        report = diagnose(self._settings(self._good()), "PreToolUse",
                          matcher="Read")
        self.assertEqual(report["overall"], "not-found")


if __name__ == "__main__":
    unittest.main()
