"""Tests for brain.check_ai / explain_ai_error (the "Test AI" button). Fake AI functions only:
no model is called, no settings or key file is read or written."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402


class Base(unittest.TestCase):
    NAMES = ("SETTINGS", "claude", "api", "local", "api_key")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = {n: getattr(brain, n) for n in self.NAMES}
        brain.SETTINGS = Path(self.tmp.name) / "settings.json"
        brain.api_key = lambda: ""

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(brain, name, value)
        self.tmp.cleanup()

    def mode(self, ai):
        brain.SETTINGS.write_text(json.dumps({"ai": ai}))


class ExplainTest(unittest.TestCase):
    def says(self, mode, error, *words):
        problem, fix = brain.explain_ai_error(mode, error)
        for word in words:
            self.assertIn(word.lower(), (problem + " " + fix).lower())
        return problem, fix

    def test_claude_logged_out_is_explained_with_the_fix(self):
        self.says("claude", RuntimeError("Not logged in · Please run /login"),
                  "not logged in", "type  claude")

    def test_claude_not_installed(self):
        self.says("claude", RuntimeError("Claude Code is not installed. Install it and log in"),
                  "not installed")

    def test_timeouts_of_any_kind(self):
        self.says("claude", subprocess.TimeoutExpired("claude", 75), "did not answer in time")
        self.says("api", RuntimeError("Request timed out."), "did not answer in time")

    def test_plan_limit(self):
        self.says("claude", RuntimeError("You've hit your limit · resets 5pm"), "limit")
        self.says("api", RuntimeError("Error code: 429 rate_limit_error"), "limit")

    def test_api_key_problems(self):
        self.says("api", RuntimeError("No Claude API key saved. Pick it again"), "no claude api key")
        self.says("api", RuntimeError("invalid x-api-key"), "not accepted")
        self.says("api", RuntimeError("Your credit balance is too low"), "no credit")

    def test_free_ai_problems(self):
        self.says("local", RuntimeError("The free AI (Ollama) is not running or not installed. "
                                        "See README.md"), "ollama", "systemctl")
        self.says("local", RuntimeError("The free AI model is not downloaded yet. "
                                        "Run: ollama pull qwen3.5:2b"), "not downloaded",
                  "ollama pull qwen3.5:2b")

    def test_offline_and_unknown(self):
        self.says("api", RuntimeError("Connection error."), "internet")
        problem, fix = self.says("claude", RuntimeError("something odd happened"), "something odd")
        self.assertTrue(fix)
        self.assertTrue(brain.explain_ai_error("claude", RuntimeError(""))[0])


class CheckTest(Base):
    def test_working_subscription(self):
        self.mode("claude")
        brain.claude = lambda *a, **k: {"answer_md": " The connection works. "}
        out = brain.check_ai()
        self.assertTrue(out["ok"])
        self.assertEqual((out["mode"], out["reply"], out["problem"]),
                         ("claude", "The connection works.", ""))
        self.assertFalse(out["backup"])

    def test_failure_becomes_words_and_notes_the_backup_key(self):
        self.mode("claude")
        brain.api_key = lambda: "sk-test"

        def broken(*a, **k):
            raise RuntimeError("Not logged in · Please run /login")
        brain.claude = broken
        calls = []
        brain.api = lambda *a, **k: calls.append(1) or {"answer_md": "x"}
        out = brain.check_ai("claude")
        self.assertFalse(out["ok"])
        self.assertIn("not logged in", out["problem"].lower())
        self.assertTrue(out["backup"], "tells the student a key would catch this")
        self.assertEqual(calls, [], "the check never falls back silently: the answer is honest")

    def test_each_mode_calls_only_its_own_function(self):
        seen = []
        brain.claude = lambda *a, **k: seen.append("claude") or {"answer_md": "ok"}
        brain.api = lambda *a, **k: seen.append("api") or {"answer_md": "ok"}
        brain.local = lambda *a, **k: seen.append("local") or {"answer_md": "ok"}
        for mode in ("api", "local", "claude"):
            self.assertTrue(brain.check_ai(mode)["ok"])
        self.assertEqual(seen, ["api", "local", "claude"])

    def test_off_needs_no_call_and_unknown_mode_uses_the_saved_one(self):
        brain.claude = brain.api = brain.local = lambda *a, **k: self.fail("no call expected")
        out = brain.check_ai("off")
        self.assertTrue(out["ok"])
        self.assertIn("off", out["reply"].lower())
        self.mode("off")
        self.assertEqual(brain.check_ai("nonsense")["mode"], "off")

    def test_empty_or_odd_replies_are_failures_not_crashes(self):
        brain.claude = lambda *a, **k: {"answer_md": "   "}
        self.assertFalse(brain.check_ai("claude")["ok"])
        brain.claude = lambda *a, **k: "just text"
        self.assertEqual(brain.check_ai("claude")["reply"], "just text")
        brain.claude = lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("c", 1))
        out = brain.check_ai("claude")
        self.assertFalse(out["ok"])
        self.assertIsInstance(out["seconds"], float)


if __name__ == "__main__":
    unittest.main()
