"""Tests for hook_doctor.events."""

import unittest

from hook_doctor.events import (
    BLOCKING_EVENTS,
    COMMON_TOOLS,
    JSON_DECISION_EVENTS,
    KNOWN_EVENTS,
    NONZERO_BLOCKING_EVENTS,
    can_block,
    is_known_event,
    suggest_event,
)


class TestEvents(unittest.TestCase):
    def test_all_34_events_present(self):
        expected = [
            "ConfigChange", "CwdChanged", "DirectoryAdded", "Elicitation",
            "ElicitationResult", "FileChanged", "InstructionsLoaded",
            "MessageDisplay", "Notification", "PermissionDenied",
            "PermissionRequest", "PostCompact", "PostModelSwitch",
            "PostToolBatch", "PostToolUse", "PostToolUseFailure",
            "PreCompact", "PreModelSwitch", "PreSkillShellCommand",
            "PreToolUse", "SessionEnd", "SessionStart", "Setup", "Stop",
            "StopFailure", "SubagentStart", "SubagentStop", "TaskCompleted",
            "TaskCreated", "TeammateIdle", "UserPromptExpansion",
            "UserPromptSubmit", "WorktreeCreate", "WorktreeRemove",
        ]
        self.assertEqual(len(KNOWN_EVENTS), 34)
        self.assertEqual(sorted(KNOWN_EVENTS), sorted(expected))
        for event in expected:
            self.assertTrue(is_known_event(event), event)

    def test_unknown_event_not_known(self):
        self.assertFalse(is_known_event("PretoolUse"))
        self.assertFalse(is_known_event("BeforeToolUse"))
        self.assertFalse(is_known_event(""))

    def test_suggest_event_misspelling(self):
        self.assertIn("PreToolUse", suggest_event("PretoolUse"))
        self.assertIn("PreToolUse", suggest_event("PreTooluse"))

    def test_suggest_event_nothing_close(self):
        self.assertEqual(suggest_event("zzz-no-such-event"), [])

    def test_blocking_events(self):
        # Exit 2 blocks on these 17 events (hooks reference per-event table).
        expected_blocking = [
            "ConfigChange", "Elicitation", "ElicitationResult", "PreCompact",
            "PreModelSwitch", "PreSkillShellCommand", "PreToolUse",
            "PostToolBatch", "Stop", "SubagentStop", "TaskCompleted",
            "TaskCreated", "TeammateIdle", "UserPromptExpansion",
            "UserPromptSubmit", "WorktreeCreate", "WorktreeRemove",
        ]
        self.assertEqual(len(BLOCKING_EVENTS), 17)
        self.assertEqual(sorted(BLOCKING_EVENTS), sorted(expected_blocking))
        for event in expected_blocking:
            self.assertTrue(can_block(event), event)
        # Exit 2 does not block on the rest.
        for event in ("PostToolUse", "PostToolUseFailure", "Notification",
                      "SessionStart", "SessionEnd", "Setup", "PostCompact",
                      "SubagentStart", "StopFailure", "PermissionDenied",
                      "MessageDisplay", "CwdChanged", "DirectoryAdded",
                      "FileChanged", "InstructionsLoaded"):
            self.assertFalse(can_block(event), event)
        # PermissionRequest decides via JSON only.
        self.assertFalse(can_block("PermissionRequest"))

    def test_nonzero_blocking_events(self):
        self.assertEqual(NONZERO_BLOCKING_EVENTS, {"WorktreeCreate", "WorktreeRemove"})

    def test_json_decision_events(self):
        self.assertEqual(JSON_DECISION_EVENTS, {"PreToolUse", "PermissionRequest"})

    def test_common_tools_are_strings(self):
        self.assertIn("Bash", COMMON_TOOLS)
        self.assertIn("Edit", COMMON_TOOLS)
        self.assertTrue(all(isinstance(t, str) for t in COMMON_TOOLS))


if __name__ == "__main__":
    unittest.main()
