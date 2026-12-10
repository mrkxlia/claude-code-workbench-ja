"""analyze_sessions.py のテスト。ログ形式の変化で数え方が壊れたときに CI で気づくためのもの。

テスト用ログはすべてこのファイルの中で作る（実ログは使わない）。各ケースの形は、
Claude Code の transcript と openai/codex の RolloutLine（2026-12-10 時点のソース）に合わせている。
実行: python3 -m unittest discover -s plugins/usage-review/tests
"""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "skills" / "usage-review" / "scripts" / "analyze_sessions.py"
spec = importlib.util.spec_from_file_location("analyze_sessions", SCRIPT)
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

T0 = "2026-12-09T10:00:0{}Z"


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def user(text, ts="2026-12-09T10:00:00Z", **kw):
    return dict({"type": "user", "timestamp": ts, "cwd": "/p", "message": {"role": "user", "content": text}}, **kw)


def asst(mid, out=10, cr=100, cw=0, ts="2026-12-09T10:00:01Z", request_id=None, content=None, **kw):
    d = {"type": "assistant", "timestamp": ts, "cwd": "/p",
         "message": {"id": mid, "model": "claude-x", "content": content or [],
                     "usage": {"input_tokens": 1, "cache_read_input_tokens": cr,
                               "cache_creation_input_tokens": cw, "output_tokens": out}}}
    if request_id:
        d["requestId"] = request_id
    d.update(kw)
    return d


def rl(typ, payload, ts="2026-12-09T10:00:00Z"):
    return {"timestamp": ts, "type": typ, "payload": payload}


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        A.main(list(args) + ["--days", "0"] if "--compare-at" not in args else list(args))
    return json.loads(buf.getvalue())


class ClaudeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name) / "projects"

    def tearDown(self):
        self.tmp.cleanup()

    def summary(self):
        return run("--agent", "claude", "--claude-dir", str(self.root))["summary"]["claude"]

    def test_streamed_lines_of_one_response_count_once(self):
        write(self.root / "p/s.jsonl", [user("hi"), asst("m1", out=5), asst("m1", out=10), asst("m1", out=10)])
        s = self.summary()
        self.assertEqual(s["tokens"]["output"], 10)

    def test_resume_copy_in_another_file_counts_once(self):
        write(self.root / "p/s1.jsonl", [user("hi"), asst("m1", out=1000)])
        os.utime(self.root / "p/s1.jsonl", (1, 1))  # 古いほう（コピー元）
        write(self.root / "p/s2.jsonl", [user("hi"), asst("m1", out=1000), user("again"), asst("m2", out=10)])
        self.assertEqual(self.summary()["tokens"]["output"], 1010)

    def test_missing_request_id_does_not_split_one_response(self):
        write(self.root / "p/s.jsonl", [user("hi"), asst("m1", out=10, request_id="r1"), asst("m1", out=10)])
        self.assertEqual(self.summary()["tokens"]["output"], 10)

    def test_old_sidechain_lines_become_subagent_session(self):
        write(self.root / "p/main.jsonl", [user("hi"), asst("m1", out=1000),
                                          user("sub", isSidechain=True), asst("m2", out=10, isSidechain=True)])
        s = self.summary()
        self.assertEqual((s["sessions"], s["subagent_transcripts"]), (1, 1))

    def test_cache_miss_heuristic_and_idle(self):
        write(self.root / "p/s.jsonl", [
            user("hi"),
            asst("m1", cr=0, cw=50000, ts="2026-12-09T10:00:01Z"),
            asst("m2", cr=50000, cw=100, ts="2026-12-09T10:00:05Z"),
            asst("m3", cr=0, cw=50200, ts="2026-12-09T11:30:00Z"),   # 離席後
            asst("m4", cr=50200, cw=100, ts="2026-12-09T11:30:05Z"),
            asst("m5", cr=1000, cw=49400, ts="2026-12-09T11:30:09Z"),  # 離席なし
        ])
        s = self.summary()
        self.assertEqual((s["cache_misses"], s["cache_misses_after_idle"]), (2, 1))

    def test_cache_miss_reason_from_diagnostics_wins(self):
        a = asst("m2", cr=0, cw=50000, ts="2026-12-09T10:00:05Z")
        a["message"]["diagnostics"] = {"cache_miss_reason": "tools_changed"}
        write(self.root / "p/s.jsonl", [user("hi"), asst("m1", cr=0, cw=50000), a])
        s = self.summary()
        self.assertEqual(s["cache_misses"], 1)
        self.assertEqual(s["cache_miss_reasons"], {"tools_changed": 1})

    def test_rejection_is_not_failure_and_errors_are_by_tool(self):
        tu = [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "make"}},
              {"type": "tool_use", "id": "t2", "name": "Edit", "input": {}}]
        write(self.root / "p/s.jsonl", [user("hi"), asst("m1", content=tu), {
            "type": "user", "timestamp": "2026-12-09T10:00:02Z", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "make: *** Error 2"},
                {"type": "tool_result", "tool_use_id": "t2", "is_error": True,
                 "content": "The user doesn't want to proceed with this tool use."}]}}])
        s = self.summary()
        self.assertEqual(s["tool_errors_by_tool"], [["Bash", 1]])
        self.assertEqual(s["tool_rejected"], 1)

    def test_malformed_lines_do_not_stop_the_run(self):
        write(self.root / "p/s.jsonl", ["[1,2]", "not json", user("hi", ts="2026-12-09T10:00:00"),
                                        {"type": "assistant", "timestamp": T0.format(1), "message": "oops"},
                                        {"type": "assistant", "message": {"id": "x", "usage": "bad", "content": [
                                            {"type": "tool_use", "id": "t", "name": "Bash", "input": "ls"}]}},
                                        asst("m1", out=7)])
        self.assertEqual(self.summary()["tokens"]["output"], 7)

    def test_secret_in_command_is_masked(self):
        tu = [{"type": "tool_use", "id": f"t{i}", "name": "Bash",
               "input": {"command": "curl -H 'Authorization: Bearer sk-abcdefghijklmnop' https://x"}} for i in range(3)]
        write(self.root / "p/s.jsonl", [user("hi"), asst("m1", content=tu)])
        out = run("--agent", "claude", "--claude-dir", str(self.root))
        cmds = json.dumps(out["top_sessions"][0]["repeated_commands"])
        self.assertNotIn("sk-abcdefghijklmnop", cmds)


class CodexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = pathlib.Path(self.tmp.name) / "codex"
        self.day = self.home / "sessions/2026/12/09"

    def tearDown(self):
        self.tmp.cleanup()

    def out(self):
        return run("--agent", "codex", "--codex-dir", str(self.home))

    @staticmethod
    def tok(i, c, o):
        return rl("event_msg", {"type": "token_count", "info": {"total_token_usage": {
            "input_tokens": i, "cached_input_tokens": c, "output_tokens": o, "reasoning_output_tokens": 0}}})

    def head(self, sid, **meta):
        return [rl("session_meta", dict({"id": sid, "cwd": "/w", "cli_version": "0.176.0"}, **meta)),
                rl("turn_context", {"model": "gpt-a", "effort": "high"}),
                rl("event_msg", {"type": "user_message"})]

    def test_old_format_cumulative_deltas_reset_and_repeats(self):
        write(self.day / "rollout-a.jsonl", self.head("a") + [
            self.tok(1000, 0, 100), self.tok(1000, 0, 100), self.tok(5000, 0, 500),
            rl("compacted", {"message": "s"}), rl("response_item", {"type": "compaction"}),
            self.tok(800, 0, 80)])
        s = self.out()["summary"]["codex"]
        self.assertEqual(s["tokens"]["input_uncached"], 5800)
        self.assertEqual(s["compactions"], 1)
        self.assertEqual(self.out()["top_sessions"][0]["requests"], 3)

    def test_new_format_uses_records_and_keeps_earlier_old_part(self):
        write(self.day / "rollout-b.jsonl", self.head("b") + [
            self.tok(3000, 1000, 300),
            rl("token_usage_record", {"model": "gpt-b", "response_id": "r1",
                                      "usage": {"input_tokens": 700, "cached_input_tokens": 0, "output_tokens": 70},
                                      "thread_token_usage": {"input_tokens": 3700, "cached_input_tokens": 1000,
                                                             "output_tokens": 370}}),
            self.tok(3700, 1000, 370)])
        s = self.out()["summary"]["codex"]
        self.assertEqual((s["tokens"]["input_uncached"], s["tokens"]["cache_read"], s["tokens"]["output"]),
                         (2700, 1000, 370))
        self.assertEqual(s["output_tokens_by_model"], {"gpt-a": 300, "gpt-b": 70})

    def test_replayed_records_in_subagent_rollout_count_once(self):
        rec = rl("token_usage_record", {"model": "gpt-a", "response_id": "r1",
                                        "usage": {"input_tokens": 100, "output_tokens": 10}})
        write(self.day / "rollout-parent.jsonl", self.head("parent") + [rec])
        os.utime(self.day / "rollout-parent.jsonl", (1, 1))
        write(self.day / "rollout-child.jsonl", self.head("child", source={"subagent": {"review": None}}) + [
            rec, rl("token_usage_record", {"model": "gpt-a", "response_id": "r2",
                                           "usage": {"input_tokens": 50, "output_tokens": 5}})])
        out = self.out()
        s = out["summary"]["codex"]
        self.assertEqual(s["tokens"]["output"], 15)
        self.assertEqual(s["subagent_transcripts"], 1)
        self.assertEqual(out["format_health"]["codex_replayed_records"], 1)

    def test_errors_per_call_prefer_exec_end(self):
        rows = self.head("e") + [self.tok(1, 0, 1)]
        for n in range(4):
            rows.append(rl("response_item", {"type": "function_call", "name": "shell", "call_id": str(n),
                                             "arguments": json.dumps({"command": ["bash", "-lc", "make"]})}))
            rows.append(rl("response_item", {"type": "function_call_output", "call_id": str(n),
                                             "output": json.dumps({"output": "x", "metadata": {"exit_code": 1}})}))
        rows.append(rl("event_msg", {"type": "exec_command_end", "call_id": "0", "exit_code": 0}))
        write(self.day / "rollout-e.jsonl", rows)
        s = self.out()["summary"]["codex"]
        self.assertEqual(s["tool_errors_by_tool"][0][1], 3)

    def test_unknown_type_is_reported_and_malformed_skipped(self):
        write(self.day / "rollout-u.jsonl", ["[1]"] + self.head("u", git="main") + [
            rl("brand_new_item", {}), rl("event_msg", {"type": "token_count", "info": "x"}), self.tok(10, 0, 1)])
        out = self.out()
        self.assertEqual(out["format_health"]["codex_unknown_types"], {"brand_new_item": 1})
        self.assertEqual(out["format_health"]["codex_cli_versions"], {"0.176.0": 1})
        self.assertEqual(out["summary"]["codex"]["tokens"]["output"], 1)

    def test_unreadable_compressed_is_counted(self):
        write(self.day / "rollout-z.jsonl", self.head("z") + [self.tok(10, 0, 1)])
        (self.day / "rollout-y.jsonl.zst").write_bytes(b"garbage")
        out = self.out()
        if "unreadable_compressed" in out:  # zstd が使える環境では壊れたファイルとして数える
            self.assertEqual(out["unreadable_compressed"]["count"], 1)
        self.assertEqual(out["summary"]["codex"]["tokens"]["output"], 1)


class CompareTest(unittest.TestCase):
    def test_compare_at_splits_windows(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t) / "projects"
            write(root / "p/before.jsonl", [user("a", ts="2026-12-05T10:00:00Z"),
                                            asst("b1", out=100, ts="2026-12-05T10:00:01Z")])
            write(root / "p/after.jsonl", [user("a", ts="2026-12-08T10:00:00Z"),
                                           asst("a1", out=10, ts="2026-12-08T10:00:01Z")])
            out = run("--agent", "claude", "--claude-dir", str(root), "--compare-at", "2026-12-07", "--days", "3")
            row = out["comparison"]["claude"]["tokens_total"]
            self.assertEqual((row["before"], row["after"]), (201, 111))


if __name__ == "__main__":
    unittest.main()
