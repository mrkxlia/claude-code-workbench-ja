"""pickup.py のテスト（標準ライブラリの unittest だけで動かす）。

フックはサブプロセスとして起動し、本番と同じく stdin の JSON → stdout の JSON で確かめる。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "pickup.py")
SHIM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "pickup-hook.sh")

NOTE = """# 再開メモ
- いまどこ: 保存ボタンだけ未実装
- 次の一歩: src/save.ts を開いて onSave を書く
- 詰まり: なし
"""


def git(cwd, *args):
    subprocess.run(["git", "-C", cwd, *args], check=True, capture_output=True)


class PickupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.conf = os.path.join(self.tmp, "conf")
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        git(self.proj, "init", "-q")
        git(self.proj, "config", "user.email", "t@example.com")
        git(self.proj, "config", "user.name", "t")
        with open(os.path.join(self.proj, "a.txt"), "w", encoding="utf-8") as f:
            f.write("one\n")
        git(self.proj, "add", ".")
        git(self.proj, "commit", "-q", "-m", "init")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_hook(self, mode, payload=None, extra_env=None, args=()):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.conf, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("PICKUP_NUDGE_MINUTES", None)
        env.update(extra_env or {})
        r = subprocess.run([sys.executable, HOOK, mode, *args], input=json.dumps(payload or {}),
                           capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def write_note(self, text=NOTE):
        os.makedirs(os.path.join(self.proj, ".claude"), exist_ok=True)
        with open(os.path.join(self.proj, ".claude", "pickup.md"), "w", encoding="utf-8") as f:
            f.write(text)

    def edit_file(self):
        with open(os.path.join(self.proj, "a.txt"), "a", encoding="utf-8") as f:
            f.write("more\n")

    def age_state(self, sid, seconds):
        path = os.path.join(self.conf, "pickup", "sessions", f"{sid}.json")
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
        st["last"] -= seconds
        with open(path, "w", encoding="utf-8") as f:
            json.dump(st, f)

    # ---- SessionStart

    def test_no_note_is_silent(self):
        out = self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        self.assertEqual(out, "")

    def test_note_shown_to_user_and_claude(self):
        self.write_note()
        out = json.loads(self.run_hook("session-start", {"session_id": "s1", "source": "startup"}))
        self.assertIn("保存ボタンだけ未実装", out["systemMessage"])
        self.assertIn("▶ 次の一歩: src/save.ts", out["systemMessage"])
        self.assertNotIn("詰まり", out["systemMessage"])  # 「なし」は出さない
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("別件ならそちらを優先", out["hookSpecificOutput"]["additionalContext"])

    def test_compact_does_not_repeat(self):
        self.write_note()
        self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        out = self.run_hook("session-start", {"session_id": "s1", "source": "compact"})
        self.assertEqual(out, "")

    def test_note_excluded_from_git(self):
        self.write_note()
        self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        status = subprocess.run(["git", "-C", self.proj, "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        self.assertNotIn("pickup.md", status)

    def test_other_projects_counted(self):
        other = os.path.join(self.tmp, "other")
        os.makedirs(os.path.join(other, ".claude"))
        with open(os.path.join(other, ".claude", "pickup.md"), "w", encoding="utf-8") as f:
            f.write(NOTE)
        env = {"CLAUDE_PROJECT_DIR": other}
        self.run_hook("session-start", {"session_id": "o1", "source": "startup"}, extra_env=env)
        self.write_note()
        out = json.loads(self.run_hook("session-start", {"session_id": "s1", "source": "startup"}))
        self.assertIn("ほかに止まっている作業 1 件", out["systemMessage"])
        listing = self.run_hook("list")
        self.assertIn("■ other", listing)
        self.assertIn("■ proj", listing)

    # ---- Stop

    def test_no_nudge_without_changes(self):
        self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        self.age_state("s1", 3600)
        self.assertEqual(self.run_hook("stop", {"session_id": "s1"}), "")

    def test_no_nudge_before_interval(self):
        self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        self.edit_file()
        self.assertEqual(self.run_hook("stop", {"session_id": "s1"}), "")

    def test_nudge_after_interval_once(self):
        self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        self.edit_file()
        self.age_state("s1", 21 * 60)
        out = json.loads(self.run_hook("stop", {"session_id": "s1"}))
        self.assertEqual(out["decision"], "block")
        self.assertIn(".claude/pickup.md", out["reason"])
        # 直後の Stop（stop_hook_active でも、そうでなくても）は促さない
        self.assertEqual(self.run_hook("stop", {"session_id": "s1", "stop_hook_active": True}), "")
        self.assertEqual(self.run_hook("stop", {"session_id": "s1"}), "")

    def test_written_note_resets_and_is_not_a_change(self):
        self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        self.edit_file()
        self.age_state("s1", 21 * 60)
        time.sleep(0.05)
        self.write_note()
        self.assertEqual(self.run_hook("stop", {"session_id": "s1"}), "")
        # メモを書いた後、メモ以外に変化が無ければ時間がたっても促さない
        self.age_state("s1", 60 * 60)
        self.assertEqual(self.run_hook("stop", {"session_id": "s1"}), "")
        # その後に作業が進めば、また間隔をあけて促す
        self.edit_file()
        out = json.loads(self.run_hook("stop", {"session_id": "s1"}))
        self.assertEqual(out["decision"], "block")

    def test_nudge_can_be_turned_off(self):
        self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        self.edit_file()
        self.age_state("s1", 3600)
        out = self.run_hook("stop", {"session_id": "s1"}, extra_env={"PICKUP_NUDGE_MINUTES": "0"})
        self.assertEqual(out, "")

    def test_forget(self):
        self.write_note()
        self.run_hook("session-start", {"session_id": "s1", "source": "startup"})
        self.assertIn("外しました", self.run_hook("forget", args=(self.proj,)))
        self.assertIn("ありません", self.run_hook("list"))

    def test_broken_stdin_is_ignored(self):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.conf, CLAUDE_PROJECT_DIR=self.proj)
        r = subprocess.run([sys.executable, HOOK, "stop"], input="not json",
                           capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0)

    # ---- シム

    def fake_python(self):
        fake = os.path.join(self.tmp, "bin")
        os.makedirs(fake, exist_ok=True)
        for name in ("python3", "python"):
            path = os.path.join(fake, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\necho 'Python was not found' >&2\nexit 49\n")
            os.chmod(path, 0o755)
        return dict(os.environ, PATH=fake + os.pathsep + "/usr/bin:/bin", CLAUDE_CONFIG_DIR=self.conf)

    def test_shim_hook_modes_swallow_broken_python(self):
        if shutil.which("bash") is None:
            self.skipTest("bash が無い")
        env = self.fake_python()
        for mode in ("session-start", "stop"):
            with self.subTest(mode=mode):
                r = subprocess.run(["bash", SHIM, mode], input="{}", capture_output=True,
                                   text=True, env=env, timeout=30)
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_shim_list_shows_broken_python(self):
        if shutil.which("bash") is None:
            self.skipTest("bash が無い")
        r = subprocess.run(["bash", SHIM, "list"], input="", capture_output=True,
                           text=True, env=self.fake_python(), timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Python was not found", r.stderr)

    def test_shim_runs_engine(self):
        if shutil.which("bash") is None:
            self.skipTest("bash が無い")
        self.write_note()
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.conf, CLAUDE_PROJECT_DIR=self.proj)
        r = subprocess.run(["bash", SHIM, "session-start"], input=json.dumps({"session_id": "s1", "source": "startup"}),
                           capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("保存ボタンだけ未実装", json.loads(r.stdout)["systemMessage"])


if __name__ == "__main__":
    unittest.main()
