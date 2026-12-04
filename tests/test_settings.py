"""Tests for hook_doctor.settings (load + validate)."""

import json
import os
import tempfile
import unittest

from hook_doctor.settings import load_settings


def _write(tmpdir, name, data):
    path = os.path.join(tmpdir, name)
    if isinstance(data, str):
        text = data
    else:
        text = json.dumps(data)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def _good_settings(command="true"):
    return {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": command}]}]}}


class TestLoadSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _load(self, data, name="settings.json"):
        return load_settings(_write(self.tmp.name, name, data))

    def test_good_settings_pass(self):
        result = self._load(_good_settings())
        self.assertEqual(result.verdict, "pass")
        self.assertEqual(len(result.hooks), 1)
        self.assertEqual(result.hooks[0]["event"], "PreToolUse")
        self.assertEqual(result.hooks[0]["matcher"], "Bash")

    def test_missing_file(self):
        result = load_settings(os.path.join(self.tmp.name, "nope.json"))
        self.assertEqual(result.verdict, "fail")
        self.assertEqual(result.errors[0]["code"], "file-not-found")

    def test_broken_json_reports_line(self):
        result = self._load('{"hooks": {"PreToolUse": [},')
        self.assertEqual(result.verdict, "fail")
        self.assertEqual(result.errors[0]["code"], "invalid-json")
        self.assertIn("line", result.errors[0]["message"])

    def test_trailing_comma_is_invalid_json(self):
        result = self._load('{"hooks": {},}')
        self.assertEqual(result.verdict, "fail")
        self.assertEqual(result.errors[0]["code"], "invalid-json")

    def test_comment_is_invalid_json(self):
        result = self._load('{"hooks": {}, // comment\n}')
        self.assertEqual(result.verdict, "fail")
        self.assertEqual(result.errors[0]["code"], "invalid-json")

    def test_array_matcher_is_error(self):
        data = {"hooks": {"PreToolUse": [{"matcher": ["Bash"], "hooks": [
            {"type": "command", "command": "true"}]}]}}
        result = self._load(data)
        self.assertEqual(result.verdict, "fail")
        codes = [f["code"] for f in result.errors]
        self.assertIn("matcher-not-string", codes)

    def test_unknown_event_with_suggestion(self):
        data = {"hooks": {"PretoolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": "true"}]}]}}
        result = self._load(data)
        self.assertEqual(result.verdict, "fail")
        error = [f for f in result.errors if f["code"] == "unknown-event"][0]
        self.assertIn("PreToolUse", error["message"])

    def test_unknown_event_allow_listed(self):
        data = {"hooks": {"BrandNewEvent": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": "true"}]}]}}
        result = load_settings(_write(self.tmp.name, "s.json", data),
                               allow_events=["BrandNewEvent"])
        self.assertEqual(result.verdict, "pass")

    def test_wrong_file_claude_json(self):
        data = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": "true"}]}]}}
        result = self._load(data, name=".claude.json")
        self.assertEqual(result.verdict, "fail")
        codes = [f["code"] for f in result.errors]
        self.assertIn("wrong-file", codes)

    def test_no_hooks_key_is_warning(self):
        result = self._load({"permissions": {}})
        self.assertEqual(result.verdict, "warnings")
        self.assertEqual(result.warnings[0]["code"], "no-hooks")

    def test_hooks_not_object(self):
        result = self._load({"hooks": ["PreToolUse"]})
        self.assertEqual(result.verdict, "fail")
        self.assertEqual(result.errors[0]["code"], "hooks-not-object")

    def test_hooks_disabled(self):
        data = _good_settings()
        data["disableAllHooks"] = True
        result = self._load(data)
        self.assertEqual(result.verdict, "fail")
        codes = [f["code"] for f in result.errors]
        self.assertIn("hooks-disabled", codes)

    def test_missing_command(self):
        data = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command"}]}]}}
        result = self._load(data)
        self.assertEqual(result.verdict, "fail")
        codes = [f["code"] for f in result.errors]
        self.assertIn("missing-command", codes)

    def test_command_not_found(self):
        result = self._load(_good_settings(command="definitely-not-a-real-command-xyz"))
        self.assertEqual(result.verdict, "fail")
        codes = [f["code"] for f in result.errors]
        self.assertIn("command-not-found", codes)

    def test_command_path_not_found(self):
        result = self._load(_good_settings(command="/nonexistent/dir/hook.sh"))
        self.assertEqual(result.verdict, "fail")
        codes = [f["code"] for f in result.errors]
        self.assertIn("command-not-found", codes)

    def test_non_command_hook_is_warning(self):
        data = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"type": "prompt", "prompt": "check this"}]}]}}
        result = self._load(data)
        self.assertEqual(result.verdict, "warnings")
        codes = [f["code"] for f in result.warnings]
        self.assertIn("non-command-hook", codes)

    def test_bad_timeout(self):
        data = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": "true", "timeout": -5}]}]}}
        result = self._load(data)
        self.assertEqual(result.verdict, "fail")
        codes = [f["code"] for f in result.errors]
        self.assertIn("bad-timeout", codes)

    def test_bad_matcher_regex(self):
        data = {"hooks": {"PreToolUse": [{"matcher": "Bash(", "hooks": [
            {"type": "command", "command": "true"}]}]}}
        result = self._load(data)
        self.assertEqual(result.verdict, "fail")
        codes = [f["code"] for f in result.errors]
        self.assertIn("matcher-bad-regex", codes)

    def test_secret_in_command_is_warning(self):
        result = self._load(_good_settings(
            command="echo sk-ant-api03-abcdefghij1234567890"))
        self.assertEqual(result.verdict, "warnings")
        codes = [f["code"] for f in result.warnings]
        self.assertIn("possible-secret", codes)

    def test_empty_matcher_group_is_warning(self):
        data = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": []}]}}
        result = self._load(data)
        self.assertEqual(result.verdict, "warnings")
        codes = [f["code"] for f in result.warnings]
        self.assertIn("group-empty", codes)

    def test_missing_argument_file_is_warning_not_error(self):
        result = self._load(_good_settings(
            command="python3 /nonexistent/dir/script.py"))
        self.assertEqual(result.verdict, "warnings")
        codes = [f["code"] for f in result.warnings]
        self.assertIn("argument-not-found", codes)

    def test_settings_not_object(self):
        result = self._load('["hooks"]')
        self.assertEqual(result.verdict, "fail")
        self.assertEqual(result.errors[0]["code"], "settings-not-object")


if __name__ == "__main__":
    unittest.main()
