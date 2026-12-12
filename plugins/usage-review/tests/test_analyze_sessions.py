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
from unittest import mock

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

    def test_cache_miss_reason_in_resumed_copy_counts_once(self):
        a = asst("m1", cr=0, cw=50000)
        a["message"]["diagnostics"] = {"cache_miss_reason": "tools_changed"}
        write(self.root / "p/s1.jsonl", [user("hi"), a])
        os.utime(self.root / "p/s1.jsonl", (1, 1))
        write(self.root / "p/s2.jsonl", [user("hi"), a, user("again"), asst("m2")])
        self.assertEqual(self.summary()["cache_miss_reasons"], {"tools_changed": 1})

    def test_thresholds_are_numbers_from_rules(self):
        t = run("--claude-dir", str(self.root), "--codex-dir", str(self.root), "--context-peak", "5")["thresholds"]
        self.assertEqual(t["context_peak_tokens"], 5)
        self.assertTrue(all(isinstance(v, (int, float)) for v in t.values()))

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

    def test_commands_with_same_head_are_not_merged(self):
        prefix = "cd /p/" + "x" * 90 + " && "
        rows = [user("hi")]
        for n, cmd in enumerate([prefix + "make a", prefix + "make b", prefix + "make c"] + ["make test"] * 3):
            rows += [asst(f"m{n}", content=[{"type": "tool_use", "id": f"t{n}", "name": "Bash", "input": {"command": cmd}}])]
        write(self.root / "p/s.jsonl", rows)
        v = run("--agent", "claude", "--claude-dir", str(self.root))["top_sessions"][0]
        self.assertEqual(v["repeated_commands"], [["make test", 3]])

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


def call(mid, tid, name, inp, ts="2026-12-09T10:00:01Z"):
    return asst(mid, ts=ts, content=[{"type": "tool_use", "id": tid, "name": name, "input": inp}])


def result(tid, err=False, content="ok"):
    return {"type": "user", "timestamp": "2026-12-09T10:00:02Z", "cwd": "/p",
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid,
                                                     "is_error": err, "content": content}]}}


class HabitTest(unittest.TestCase):
    """ツールの使い方の手がかり（その場のスクリプト・シェルでの読み取り・逐次呼び出し 等）。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name) / "projects"

    def tearDown(self):
        self.tmp.cleanup()

    def out(self):
        return run("--agent", "claude", "--claude-dir", str(self.root))

    def test_inline_scripts_shell_reads_and_recurring_setup(self):
        script = "python3 - <<'PY'\nimport json\nprint(1)\nPY"
        for n in range(3):
            write(self.root / f"p/s{n}.jsonl", [user("hi"),
                call(f"a{n}", f"t{n}a", "Bash", {"command": script}), result(f"t{n}a"),
                call(f"b{n}", f"t{n}b", "Bash", {"command": "cd /p && cat a.txt | grep x && sed -n 1,5p b"}), result(f"t{n}b"),
                call(f"c{n}", f"t{n}c", "Bash", {"command": "pip install -r req.txt && make"}), result(f"t{n}c"),
                call(f"d{n}", f"t{n}d", "Bash", {"command": "cat > f.py <<'EOF'\ngrep x\nEOF"}), result(f"t{n}d")])
        sm = self.out()["summary"]["claude"]
        h = sm["habits"]
        self.assertEqual(h["inline_script"], 3)
        self.assertEqual(h["shell_read"], 3)       # 1コマンドに cat と sed があっても1回。heredoc の中の grep は数えない
        self.assertNotIn("shell_search", h)         # パイプの後ろの grep はしぼり込みなので数えない
        self.assertEqual(sm["repeated_inline_scripts"][0]["runs"], 3)
        self.assertEqual(sm["recurring_setup"], [["pip install -r req.txt", 3]])

    def test_retry_rewrite_and_throwaway_script(self):
        write(self.root / "p/s.jsonl", [user("hi"),
            call("m1", "t1", "Bash", {"command": "make"}), result("t1", err=True),
            call("m2", "t2", "Bash", {"command": "make"}), result("t2"),
            call("m3", "t3", "Read", {"file_path": "/p/a.py"}), result("t3"),
            call("m4", "t4", "Write", {"file_path": "/p/a.py", "content": "x" * 50}), result("t4"),
            call("m5", "t5", "Read", {"file_path": "/p/a.py"}), result("t5"),
            call("m6", "t6", "Write", {"file_path": "/tmp/x/check.py", "content": "print()"}), result("t6"),
            call("m7", "t7", "Bash", {"command": "python3 /tmp/x/check.py"}), result("t7")])
        h = self.out()["summary"]["claude"]["habits"]
        self.assertEqual(h["retry_after_error"], 1)
        self.assertEqual(h["full_rewrite"], 1)
        self.assertEqual(h["throwaway_script_files"], 1)

    def test_serial_read_only_calls_and_parallel_message_breaks_run(self):
        rows = [user("hi")]
        for n in range(3):
            rows += [call(f"r{n}", f"r{n}", "Read", {"file_path": f"/p/{n}"}), result(f"r{n}")]
        rows.append(asst("par", content=[{"type": "tool_use", "id": "x1", "name": "Read", "input": {"file_path": "/p/x"}},
                                         {"type": "tool_use", "id": "x2", "name": "Grep", "input": {"pattern": "y"}}]))
        rows += [call("g1", "g1", "Grep", {"pattern": "z"}), result("g1"), user("next"),
                 call("g2", "g2", "Glob", {"pattern": "*"}), result("g2")]
        write(self.root / "p/s.jsonl", rows)
        self.assertEqual(self.out()["summary"]["claude"]["habits"]["serial_read_calls"], 3)

    def test_resumed_copy_does_not_double_tool_calls(self):
        old = [user("hi"), call("m1", "t1", "Bash", {"command": "make"}), result("t1", err=True),
               dict(user([{"type": "text", "text": "[Request interrupted by user]"}]), uuid="u1")]
        write(self.root / "p/s1.jsonl", old)
        os.utime(self.root / "p/s1.jsonl", (1, 1))
        write(self.root / "p/s2.jsonl", old + [user("again"), call("m2", "t2", "Read", {"file_path": "/p/a"}), result("t2")])
        sm = self.out()["summary"]["claude"]
        self.assertEqual(sm["tool_calls"], 2)
        self.assertEqual(sm["tool_errors_by_tool"], [["Bash", 1]])

    def test_codex_inline_retry_and_replayed_calls(self):
        home = pathlib.Path(self.tmp.name) / "codex"
        day = home / "sessions/2026/12/09"

        def fc(cid, cmd):
            return rl("response_item", {"type": "function_call", "name": "shell", "call_id": cid,
                                        "arguments": json.dumps({"command": ["bash", "-lc", cmd]})})

        def fo(cid, code):
            return rl("response_item", {"type": "function_call_output", "call_id": cid,
                                        "output": json.dumps({"output": "x", "metadata": {"exit_code": code}})})
        head = [rl("session_meta", {"id": "c", "cwd": "/w"}), rl("event_msg", {"type": "user_message"}),
                rl("event_msg", {"type": "token_count", "info": {"total_token_usage": {"input_tokens": 1, "output_tokens": 1}}})]
        write(day / "rollout-c.jsonl", head + [
            fc("1", "python3 -c 'print(1)'"), fo("1", 1), fc("2", "python3 -c 'print(1)'"), fo("2", 0),
            fc("3", "cat a.txt"), fo("3", 0)])
        os.utime(day / "rollout-c.jsonl", (1, 1))
        write(day / "rollout-d.jsonl", [rl("session_meta", {"id": "d", "cwd": "/w", "source": {"subagent": {}}}),
                                        rl("event_msg", {"type": "user_message"}), fc("1", "python3 -c 'print(1)'"), fo("1", 1)])
        out = run("--agent", "codex", "--codex-dir", str(home))
        h = out["summary"]["codex"]["habits"]
        self.assertEqual(h["inline_script"], 2)
        self.assertEqual(h["retry_after_error"], 1)
        self.assertNotIn("shell_read", h)          # Codex ではシェルが正規の読み取り手段
        self.assertEqual(out["summary"]["codex"]["tool_calls"], 3)   # 子に再生された呼び出しは数えない


class ProviderTest(unittest.TestCase):
    """Azure（Microsoft Foundry・Azure OpenAI）経由でも動き、キーや接続先の値を出さないこと。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = pathlib.Path(self.tmp.name)
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)  # 実行場所の .claude/settings.json を読まない
        self.addCleanup(os.chdir, self.cwd)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_CODE_", "ANTHROPIC_", "ENABLE_"))}
        env["CLAUDE_CONFIG_DIR"] = str(self.home / "claude")
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def report(self, *extra):
        write(self.home / "claude/projects/p/s.jsonl", [user("hi"), asst("m1", out=10)])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            A.main(["--days", "0", "--claude-dir", str(self.home / "claude/projects"),
                    "--codex-dir", str(self.home / "codex")] + list(extra))
        return buf.getvalue()

    def test_foundry_and_azure_codex_are_detected_without_values(self):
        (self.home / "claude").mkdir(parents=True)
        (self.home / "claude/settings.json").write_text(json.dumps({"env": {
            "CLAUDE_CODE_USE_FOUNDRY": "1", "ANTHROPIC_FOUNDRY_RESOURCE": "myres-private",
            "ANTHROPIC_FOUNDRY_API_KEY": "key-value-must-not-leak", "ANTHROPIC_DEFAULT_HAIKU_MODEL": "team-haiku"}}))
        os.environ["ENABLE_PROMPT_CACHING_1H"] = "1"
        (self.home / "codex").mkdir()
        (self.home / "codex/config.toml").write_text(
            'model = "my-deploy"\nmodel_provider = "azure"\n\n[model_providers.azure]\nname = "Azure OpenAI"\n'
            'base_url = "https://myres-private.openai.azure.com/openai/v1"\nenv_key = "AZURE_OPENAI_API_KEY"\n')
        out = self.report()
        prov = json.loads(out)["config"]["providers"]
        self.assertEqual(prov["claude"]["provider"], "foundry")
        self.assertEqual(sorted(prov["claude"]["flags_set"]), ["ANTHROPIC_DEFAULT_HAIKU_MODEL", "ENABLE_PROMPT_CACHING_1H"])
        self.assertEqual(prov["codex"], {"provider": "azure", "azure": True})
        for secret in ("key-value-must-not-leak", "myres-private", "team-haiku"):
            self.assertNotIn(secret, out)
        self.assertIn("claude foundry", self.report("--format", "text"))

    def test_defaults_are_direct_providers(self):
        (self.home / "codex").mkdir()
        (self.home / "codex/config.toml").write_text('model = "gpt-x"\n')
        prov = json.loads(self.report())["config"]["providers"]
        self.assertEqual(prov["claude"]["provider"], "anthropic")
        self.assertEqual(prov["codex"], {"provider": "openai", "azure": False})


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
