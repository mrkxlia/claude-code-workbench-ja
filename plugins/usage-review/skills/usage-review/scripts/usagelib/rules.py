"""経験則の閾値と、セッションのシグナルの規則（公式値ではない。変えるときはここだけ直す）。

シグナルは改善候補の手がかりであって判定ではない。解釈と改善策は references/improvement-catalog.md が持つ。
"""

# ---- 文脈・セッション ----
REPEAT_MIN = 3                 # 同一ファイルの読み取り・同一コマンドを「繰り返し」とみなす回数
LARGE_OUTPUT_CHARS = 20000     # ツール出力1件がこれを超えたら「大きい」（約5千トークン）
LONG_SESSION_PROMPTS = 30      # 1セッションのユーザー発話数がこれ以上なら「長い」
CONTEXT_PEAK_TOKENS = 150000   # Claude: 1リクエストの入力（キャッシュ込み）がこれを超えたら「膨張」（--context-peak で変更）
CONTEXT_PEAK_RATIO = 0.8       # Codex: 入力 / model_context_window がこれを超えたら「膨張」
FREQUENT_COMPACTION = 2        # 1セッションの圧縮がこれ以上なら「頻繁」

# ---- キャッシュ（Claude） ----
CACHE_MISS_MIN_CONTEXT = 10000  # 直前の文脈がこれ以上あるときだけキャッシュミスを判定する
CACHE_MISS_COUNT = 3            # 1セッションのキャッシュミスがこれ以上なら signal
IDLE_SECONDS = 300              # キャッシュミス直前の間隔がこれを超えたら「離席後の再開」として別に数える

# ---- ツールの失敗 ----
ERROR_RATE = 0.15              # ツール失敗率（ユーザーによる拒否は含めない）
ERROR_RATE_MIN_CALLS = 10

# ---- ツールの使い方（改善の候補を出すだけで、無駄と判定するものではない） ----
INLINE_SCRIPT_MIN = 5          # その場で書いて実行したスクリプト（python -c・heredoc・使い捨てファイル）の数
SHELL_FOR_TOOL_MIN = 10        # Claude: 専用ツール（Read・Grep・Glob）で済む読み取り・検索をシェルでした回数
SERIAL_RUN_MIN = 3             # Claude: 読み取り専用ツール1つだけの応答がこれ以上続いたら「同時に呼べた候補」
SERIAL_CALLS_MIN = 6           # その候補の呼び出しが1セッションでこれ以上なら signal
RETRY_MIN = 2                  # 失敗した呼び出しを、同じ入力のまま直後に繰り返した回数
READ_AFTER_EDIT_MIN = 3        # Claude: 編集・書き込みの直後に同じファイルを読み直した回数
FULL_REWRITE_MIN = 2           # Claude: 既に読んだ・書いたファイルを Write で丸ごと書き直した回数
INTERRUPT_MIN = 3              # 利用者が応答を途中で止めた回数
POLL_MIN = 3                   # sleep を含むコマンドの回数
SETUP_SESSIONS_MIN = 3         # 同じ準備コマンド（install 等）がこれ以上のセッションに出たら「毎回の準備」
SMALL_SUBAGENT_CALLS = 2       # ツール呼び出しがこれ以下のサブエージェントを「小さな委任」として数える


def thresholds(**overrides):
    """出力に載せる閾値（このモジュールの大文字の定数すべて）。"""
    out = {k.lower(): v for k, v in globals().items() if k.isupper() and isinstance(v, (int, float))}
    out.update(overrides)
    return out


def _habit(v, *keys):
    return sum(v["habits"].get(k, 0) for k in keys)


def _context_bloat(v, peak):
    if v["agent"] == "claude":
        return v["peak_context"] > peak
    return (v["peak_context_ratio"] or 0) > CONTEXT_PEAK_RATIO


# (シグナル名, 判定)。判定は session_view の値と Claude の文脈の閾値を受け取る。並びは出力の並び
SIGNALS = (
    ("context_bloat", _context_bloat),
    ("long_session", lambda v, peak: v["user_prompts"] >= LONG_SESSION_PROMPTS),
    ("frequent_compaction", lambda v, peak: v["compactions"] >= FREQUENT_COMPACTION),
    ("repeated_read", lambda v, peak: bool(v["repeated_reads"])),
    ("repeated_command", lambda v, peak: bool(v["repeated_commands"])),
    ("large_tool_output", lambda v, peak: v["large_outputs"] > 0),
    ("tool_errors", lambda v, peak: v["tool_calls"] >= ERROR_RATE_MIN_CALLS
     and v["tool_errors"] / v["tool_calls"] > ERROR_RATE),
    ("cache_misses", lambda v, peak: v["cache_misses"] >= CACHE_MISS_COUNT),
    ("inline_scripts", lambda v, peak: _habit(v, "inline_script", "throwaway_script_files") >= INLINE_SCRIPT_MIN
     or v["repeated_inline_scripts"] > 0),
    ("shell_for_builtin", lambda v, peak: _habit(v, "shell_read", "shell_search", "shell_find") >= SHELL_FOR_TOOL_MIN),
    ("serial_calls", lambda v, peak: _habit(v, "serial_read_calls") >= SERIAL_CALLS_MIN),
    ("retry_after_error", lambda v, peak: _habit(v, "retry_after_error") >= RETRY_MIN),
    ("read_after_edit", lambda v, peak: _habit(v, "read_after_edit") >= READ_AFTER_EDIT_MIN),
    ("full_rewrite", lambda v, peak: _habit(v, "full_rewrite") >= FULL_REWRITE_MIN),
    ("interrupts", lambda v, peak: _habit(v, "interrupts") >= INTERRUPT_MIN),
    ("polling", lambda v, peak: _habit(v, "sleep_calls") >= POLL_MIN),
)


def signals_for(view, peak_tokens):
    return [name for name, hit in SIGNALS if hit(view, peak_tokens)]
