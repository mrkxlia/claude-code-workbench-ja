"""エージェントに依らない共通の形。パーサーはログをこの形に直し、aggregate.finalize が数える。"""
import collections
from dataclasses import dataclass, field
from typing import Any, List, Optional


def _counter():
    return field(default_factory=collections.Counter)


@dataclass
class Usage:
    """1応答のトークン（正規化済み）。input_uncached・cache_write・cache_read の和が、その応答の文脈。"""
    ts: Any
    model: str
    input_uncached: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0
    reasoning: Optional[int] = None   # Codex だけ（output に含まれる内数）
    ttl: Optional[str] = None         # Claude のキャッシュ書込の保持時間（"1h" / "5m"）
    miss_reason: Optional[str] = None  # Claude が記録したキャッシュミスの原因（diagnostics.cache_miss_reason）

    @property
    def context(self):
        return self.input_uncached + self.cache_write + self.cache_read


@dataclass
class ToolCall:
    name: str
    input: Any = None                  # 同じ呼び出しかの判定に使う（Claude は dict、Codex は arguments の生値）
    command: Optional[str] = None      # シェルで実行したコマンド
    read_path: Optional[str] = None    # ファイルの読み取りなら、そのパス
    error: bool = False
    rejected: bool = False             # 利用者の拒否・フックによる阻止（失敗には数えない）
    large_outputs: int = 0             # 大きな出力の数（Codex は1呼び出しに複数の出力がありうる）

    @property
    def file_path(self):
        p = self.input.get("file_path") if isinstance(self.input, dict) else None
        return p if isinstance(p, str) else None


@dataclass
class Session:
    agent: str
    session_id: str
    file: str
    project: Optional[str] = None
    branch: Optional[str] = None
    subagent: bool = False
    start: Any = None
    end: Any = None
    user_prompts: int = 0
    compactions: int = 0
    interrupts: int = 0
    efforts: collections.Counter = _counter()
    peak_context_ratio: Optional[float] = None
    # エージェントごとの違い（パーサーが決める）
    detect_cache_misses: bool = False  # トークンの変化からキャッシュミスを推定する（Claude）
    native_file_tools: bool = False    # シェル以外に Read・Grep・Glob がある（Claude）。シェルでの読み取りを数える
    # 数える材料（パーサーが入れる。重複除去は済ませておく）
    usages: List[Usage] = field(default_factory=list)
    calls: List[ToolCall] = field(default_factory=list)
    responses: list = field(default_factory=list)  # 応答ごとのツール名の並び。None は利用者の発話・区切り
    orphan_errors: collections.Counter = _counter()  # 呼び出しと結びつかない失敗（名前は "?"）
    orphan_large_outputs: int = 0
    # 集計結果（aggregate.finalize が入れる）
    tokens: collections.Counter = _counter()
    models: collections.Counter = _counter()   # model -> 出力トークン
    requests: int = 0
    peak_context: int = 0
    cache_misses: int = 0
    cache_misses_after_idle: int = 0
    cache_ttl: collections.Counter = _counter()
    cache_miss_reasons: collections.Counter = _counter()
    tool_calls: collections.Counter = _counter()
    tool_errors: collections.Counter = _counter()
    tool_rejected: int = 0
    large_outputs: int = 0
    reads: collections.Counter = _counter()
    commands: collections.Counter = _counter()
    habits: collections.Counter = _counter()
    script_hashes: collections.Counter = _counter()  # その場のスクリプト本文のハッシュ（本文は持たない）
    setup_cmds: set = field(default_factory=set)

    def touch(self, ts):
        if ts is None:
            return
        if self.start is None or ts < self.start:
            self.start = ts
        if self.end is None or ts > self.end:
            self.end = ts

    @property
    def tokens_total(self):
        return sum(v for k, v in self.tokens.items() if k != "reasoning")


@dataclass
class FormatHealth:
    """ログ形式が変わった兆候。数え方が黙って壊れたことに気づくために出す。"""
    claude_versions: collections.Counter = _counter()
    claude_assistant_without_usage: int = 0
    codex_cli_versions: collections.Counter = _counter()
    codex_unknown_types: collections.Counter = _counter()
    codex_replayed_records: int = 0
    codex_replayed_calls: int = 0

    def view(self):
        return {"claude_versions": dict(self.claude_versions.most_common(5)),
                "claude_assistant_without_usage": self.claude_assistant_without_usage,
                "codex_cli_versions": dict(self.codex_cli_versions.most_common(5)),
                "codex_unknown_types": dict(self.codex_unknown_types),
                "codex_replayed_records": self.codex_replayed_records,
                "codex_replayed_calls": self.codex_replayed_calls}


@dataclass
class Scan:
    """1回の読み取りの条件と、ファイルをまたいで持つ状態。"""
    since: Any = None
    until: Any = None
    claude_seen: set = field(default_factory=set)   # message.id・利用者の行の uuid（再開でのコピーを二重に数えない）
    codex_seen: set = field(default_factory=set)    # response_id と "call:" + call_id（fork・サブエージェントの再生分）
    unreadable: list = field(default_factory=list)
    compressed_skipped: list = field(default_factory=list)
    fmt: FormatHealth = field(default_factory=FormatHealth)
