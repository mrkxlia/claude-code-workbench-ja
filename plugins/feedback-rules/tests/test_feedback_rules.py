"""feedback_rules.py のテスト（標準ライブラリの unittest だけで動かす）。

フックはサブプロセスとして起動し、本番と同じく stdin の JSON → stdout の JSON で確かめる。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "feedback_rules.py")
SHIM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "feedback-hook.sh")

RULE_WARN_BASH = """---
name: no-rm-rf
count: 1
enforce:
  - event: pre_bash
    when: 'rm -rf'
    message: 'rm -rf は使わないこと。'
---
rm -rf を使わない。
"""

RULE_STOP_TODO = """---
name: no-todo
count: 3
enforce:
  - event: stop_check
    changed: '*.txt'
    check: '! grep -q TODO "$FILE"'
    message: 'TODO が残っています。'
---
TODO を残さない。
"""


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com"))


class HookTestBase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.fb = os.path.join(self.root, ".claude", "feedback")
        os.makedirs(self.fb)
        git(self.root, "init", "-q")
        with open(os.path.join(self.root, "a.txt"), "w") as f:
            f.write("clean\n")
        git(self.root, "add", "a.txt")
        git(self.root, "commit", "-q", "-m", "init")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def write_rule(self, name, text):
        with open(os.path.join(self.fb, name + ".md"), "w", encoding="utf-8") as f:
            f.write(text)

    def run_hook(self, cmd, payload):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.root, CLAUDE_FEEDBACK_DIR=self.fb)
        r = subprocess.run([sys.executable, "-B", HOOK, cmd], input=json.dumps(payload),
                           capture_output=True, text=True, cwd=self.root, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = [ln for ln in r.stdout.splitlines() if ln.strip()]
        return json.loads(out[-1]) if out else None

    def write(self, rel, text):
        with open(os.path.join(self.root, rel), "w") as f:
            f.write(text)


class PreToolUseWarnTest(HookTestBase):
    def test_warn_reaches_claude_and_user(self):
        self.write_rule("no-rm-rf", RULE_WARN_BASH)
        out = self.run_hook("guard", {"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}})
        self.assertIn("rm -rf は使わないこと", out["systemMessage"])
        hso = out["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "PreToolUse")
        self.assertIn("rm -rf は使わないこと", hso["additionalContext"])
        self.assertNotIn("permissionDecision", hso)   # warn は止めない


class StopCheckBaselineTest(HookTestBase):
    def test_change_before_session_is_ignored(self):
        self.write_rule("no-todo", RULE_STOP_TODO)
        self.write("a.txt", "TODO from earlier work\n")          # セッション前からの変更
        self.run_hook("inject", {"session_id": "s1", "prompt": "hello"})
        self.assertTrue(os.path.isfile(os.path.join(self.fb, ".baseline.s1.json")))
        out = self.run_hook("stop-check", {"session_id": "s1"})
        self.assertIsNone(out)

    def test_change_in_session_is_checked(self):
        self.write_rule("no-todo", RULE_STOP_TODO)
        self.run_hook("inject", {"session_id": "s2", "prompt": "hello"})
        self.write("b.txt", "TODO new\n")                       # セッション中の新規ファイル
        out = self.run_hook("stop-check", {"session_id": "s2"})
        self.assertEqual(out.get("decision"), "block")

    def test_pre_session_file_edited_again_is_checked(self):
        self.write_rule("no-todo", RULE_STOP_TODO)
        self.write("a.txt", "work in progress\n")
        self.run_hook("inject", {"session_id": "s3", "prompt": "hello"})
        self.write("a.txt", "work in progress\nTODO added in session\n")
        out = self.run_hook("stop-check", {"session_id": "s3"})
        self.assertEqual(out.get("decision"), "block")

    def test_loop_cutoff_is_shown_to_user(self):
        # シムは stderr を捨てるので、打ち切りの知らせは stdout の systemMessage で届く必要がある
        self.write_rule("no-todo", RULE_STOP_TODO)
        self.run_hook("inject", {"session_id": "s5", "prompt": "hello"})
        self.write("b.txt", "TODO new\n")
        out = self.run_hook("stop-check", {"session_id": "s5"})
        while out and out.get("decision") == "block":
            out = self.run_hook("stop-check", {"session_id": "s5", "stop_hook_active": True})
        self.assertIn("ループを打ち切ります", out["systemMessage"])
        self.assertNotIn("decision", out)

    def test_baseline_is_written_once(self):
        self.run_hook("inject", {"session_id": "s4", "prompt": "hello"})
        self.write("c.txt", "later\n")
        self.run_hook("inject", {"session_id": "s4", "prompt": "again"})
        with open(os.path.join(self.fb, ".baseline.s4.json")) as f:
            self.assertNotIn("c.txt", json.load(f))


@unittest.skipIf(shutil.which("bash") is None, "bash が無い")
class ShimTest(HookTestBase):
    def fake_python_env(self):
        fake = os.path.join(self.root, "fakebin")
        os.makedirs(fake, exist_ok=True)
        for name in ("python3", "python"):
            path = os.path.join(fake, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\necho 'Python was not found' >&2\nexit 49\n")
            os.chmod(path, 0o755)
        return dict(os.environ, PATH=fake + os.pathsep + "/usr/bin:/bin",
                    CLAUDE_PROJECT_DIR=self.root, CLAUDE_FEEDBACK_DIR=self.fb)

    def test_hook_modes_swallow_broken_python(self):
        env = self.fake_python_env()
        for mode in ("inject", "guard", "stop-check"):
            with self.subTest(mode=mode):
                r = subprocess.run(["bash", SHIM, mode], input="{}", capture_output=True,
                                   text=True, cwd=self.root, env=env, timeout=30)
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_doctor_shows_broken_python(self):
        r = subprocess.run(["bash", SHIM, "doctor"], input="", capture_output=True,
                           text=True, cwd=self.root, env=self.fake_python_env(), timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Python was not found", r.stderr)

    def test_guard_decision_passes_through_shim(self):
        self.write_rule("no-rm-rf", RULE_WARN_BASH)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.root, CLAUDE_FEEDBACK_DIR=self.fb)
        payload = {"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}}
        r = subprocess.run(["bash", SHIM, "guard"], input=json.dumps(payload), capture_output=True,
                           text=True, cwd=self.root, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("rm -rf は使わないこと", r.stdout)


if __name__ == "__main__":
    unittest.main()
