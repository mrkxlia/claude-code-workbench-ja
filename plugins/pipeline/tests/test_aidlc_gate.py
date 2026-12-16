"""aidlc_gate.py のテスト（標準ライブラリの unittest だけで動かす）。

フックはサブプロセスとして起動し、本番と同じく stdin の JSON → stdout の JSON で確かめる。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
ENGINE = os.path.join(HOOKS, "aidlc_gate.py")
SHIM = os.path.join(HOOKS, "aidlc-gate-hook.sh")

V2 = "aidlc/spaces/default/intents/261216-login"


class AidlcGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.data = os.path.join(self.tmp, "data")
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_hook(self, payload, cmd=None):
        env = dict(os.environ, CLAUDE_PLUGIN_DATA=self.data, CLAUDE_PROJECT_DIR=self.proj)
        r = subprocess.run(cmd or [sys.executable, ENGINE], input=json.dumps(payload),
                           capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def write(self, rel, tool="Write", sid="s1"):
        return self.run_hook({"session_id": sid, "hook_event_name": "PostToolUse", "tool_name": tool,
                              "tool_input": {"file_path": os.path.join(self.proj, rel)}})

    def context(self, out):
        self.assertNotEqual(out, "", "促しが出なかった")
        o = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(o["hookEventName"], "PostToolUse")
        return o["additionalContext"]

    # ---- 対象になるファイル

    def test_v2_stage_artifact_nudges(self):
        ctx = self.context(self.write(f"{V2}/inception/requirements-analysis/requirements.md"))
        self.assertIn(f"{V2}/inception/requirements-analysis/requirements.md", ctx)
        self.assertIn("gate-summary", ctx)
        self.assertIn("AskUserQuestion", ctx)
        self.assertIn("全文は貼らない", ctx)

    def test_v2_construction_unit_and_edit_tool(self):
        out = self.write(f"{V2}/construction/billing/functional-design/functional-spec.md", tool="Edit")
        self.context(out)

    def test_v2_codekb_nudges(self):
        self.context(self.write("aidlc/spaces/default/codekb/app/architecture.md"))

    def test_v1_aidlc_docs_nudges(self):
        self.context(self.write("aidlc-docs/inception/requirements/requirements.md", tool="MultiEdit"))

    def test_windows_separators(self):
        out = self.run_hook({"session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "Write",
                             "tool_input": {"file_path": "C:\\work\\app\\aidlc-docs\\inception\\plans\\x-plan.md"}})
        self.context(out)

    # ---- 対象にならないファイル

    def test_bookkeeping_files_are_silent(self):
        for rel in [
            f"{V2}/aidlc-state.md",
            f"{V2}/audit/host-clone.md",
            f"{V2}/verification/phase-check-inception.md",
            f"{V2}/initialization/workspace-detection/workspace-findings.md",
            f"{V2}/inception/requirements-analysis/requirements-analysis-questions.md",
            f"{V2}/inception/requirements-analysis/memory.md",
            f"{V2}/.aidlc-engine/x.md",
            f"{V2}/archive/2026-12-16-requirements-analysis/requirements.md",
            "aidlc/spaces/default/memory/team.md",
            "aidlc/spaces/default/knowledge/glossary.md",
            "aidlc-docs/aidlc-state.md",
            "aidlc-docs/audit.md",
            "aidlc-docs/inception/requirements/requirement-verification-questions.md",
            f"{V2}/inception/requirements-analysis/plan.json",
            "docs/requirements.md",
            "src/aidlc-docs.md",
        ]:
            with self.subTest(rel=rel):
                self.assertEqual(self.write(rel), "")

    def test_other_tools_are_silent(self):
        out = self.run_hook({"session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "Read",
                             "tool_input": {"file_path": f"{self.proj}/{V2}/inception/units-generation/unit-of-work.md"}})
        self.assertEqual(out, "")

    # ---- 促しすぎない

    def test_once_per_stage_until_user_replies(self):
        stage = f"{V2}/inception/requirements-analysis"
        self.context(self.write(f"{stage}/requirements.md"))
        self.assertEqual(self.write(f"{stage}/requirements.md", tool="Edit"), "")
        self.assertEqual(self.write(f"{stage}/glossary.md"), "")
        # 別のステージは別に1回
        self.context(self.write(f"{V2}/inception/units-generation/unit-of-work.md"))

    def test_picker_answer_resets(self):
        rel = f"{V2}/inception/requirements-analysis/requirements.md"
        self.context(self.write(rel))
        self.run_hook({"session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion"})
        # 差し戻しで作り直したら、もう一度伝える
        self.context(self.write(rel, tool="Edit"))

    def test_user_prompt_resets(self):
        rel = "aidlc-docs/inception/requirements/requirements.md"
        self.context(self.write(rel))
        self.assertEqual(self.run_hook({"session_id": "s1", "hook_event_name": "UserPromptSubmit",
                                        "prompt": "Request changes"}), "")
        self.context(self.write(rel))

    def test_sessions_are_separate(self):
        rel = f"{V2}/inception/requirements-analysis/requirements.md"
        self.context(self.write(rel, sid="a"))
        self.context(self.write(rel, sid="b"))

    # ---- 壊れた入力でも止めない

    def test_garbage_input_is_silent(self):
        env = dict(os.environ, CLAUDE_PLUGIN_DATA=self.data)
        for raw in ["", "not json", "[]", '{"hook_event_name": "PostToolUse", "tool_name": "Write"}']:
            with self.subTest(raw=raw):
                r = subprocess.run([sys.executable, ENGINE], input=raw, capture_output=True,
                                   text=True, env=env, timeout=30)
                self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_shim_runs_engine(self):
        if shutil.which("bash") is None:
            self.skipTest("bash が無い")
        out = self.run_hook({"session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "Write",
                             "tool_input": {"file_path": f"{self.proj}/{V2}/inception/user-stories/stories.md"}},
                            cmd=["bash", SHIM])
        self.context(out)

    def test_malformed_state_still_nudges(self):
        os.makedirs(self.data + "/aidlc-gate", exist_ok=True)
        for bad in ["[]", '{"nudged": "x"}', "not json"]:
            with self.subTest(bad=bad):
                with open(os.path.join(self.data, "aidlc-gate", "s1.json"), "w", encoding="utf-8") as f:
                    f.write(bad)
                self.context(self.write(f"{V2}/inception/requirements-analysis/requirements.md"))

    def test_parallel_writes_all_recorded(self):
        env = dict(os.environ, CLAUDE_PLUGIN_DATA=self.data, CLAUDE_PROJECT_DIR=self.proj)
        procs = []
        for n in range(12):
            payload = {"session_id": "p", "hook_event_name": "PostToolUse", "tool_name": "Write",
                       "tool_input": {"file_path": f"{self.proj}/{V2}/construction/u{n}/code-generation/summary.md"}}
            pr = subprocess.Popen([sys.executable, ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=env)
            procs.append((pr, json.dumps(payload)))
        outs = [pr.communicate(raw, timeout=30) for pr, raw in procs]
        self.assertTrue(all(o and not e for o, e in outs), outs)
        self.assertEqual([p for p in os.listdir(os.path.join(self.data, "aidlc-gate")) if p.endswith(".tmp")], [])

    def test_shim_swallows_broken_python(self):
        if shutil.which("bash") is None:
            self.skipTest("bash が無い")
        fake = os.path.join(self.tmp, "bin")
        os.makedirs(fake)
        for name in ("python3", "python"):
            path = os.path.join(fake, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\necho 'Python was not found' >&2\nexit 49\n")
            os.chmod(path, 0o755)
        env = dict(os.environ, PATH=fake + os.pathsep + "/usr/bin:/bin", CLAUDE_PLUGIN_DATA=self.data)
        r = subprocess.run(["bash", SHIM], input="{}", capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
