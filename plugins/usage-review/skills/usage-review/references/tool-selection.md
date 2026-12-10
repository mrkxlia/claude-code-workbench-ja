# 道具の選び方 — 目的と制約から既存の本体機能・OSS を選ぶ

**確認日: 2026-12-10**。スター数・最終更新は事実として載せるが、採用理由にはしない。
確認日から90日を過ぎていたら、SKILL.md の Step 1 に従って候補を引き直す（この分野は月単位で入れ替わる）。

## 目次

- 判断の順序
- 早見表（目的 × 対象）
- 候補の詳細
- 制約で外れるもの

## 判断の順序

1. **本体で足りるか** — Claude Code だけが対象なら `/usage`（コスト・モデル別・キャッシュ率・プラン利用の内訳と推奨。`f` で適用）、
   `/insights`（直近の使い方の摩擦と CLAUDE.md 提案を HTML に出す）、`/context`（文脈の内訳）。インストール不要なので最初に勧める。
   Codex は `/status` で今のセッションのトークンが見える
2. **目的は1つに絞れるか** — 「金額を知りたい」「上限に当たるペースを知りたい」「無駄を減らしたい」「チームで見たい」で道具が違う
3. **制約** — インストール可否（npm・pip）、ネットワーク可否、OS（macOS 専用アプリがある）、テレメトリを許すか
4. **どれも入れられない・横断で無駄を見たい** — このスキル同梱の `scripts/analyze_sessions.py`（標準ライブラリのみ・ネットワーク不使用）

## 早見表（目的 × 対象）

| 目的 | Claude Code だけ | Codex だけ | 両方・横断 |
|---|---|---|---|
| 金額・日次/月次の集計 | `/usage` → 足りなければ ccusage | ccusage | **ccusage**（`--by-agent --json`）／TUI が欲しければ tokscale |
| 上限に当たるペース（5時間枠・burn rate） | Claude-Code-Usage-Monitor・`/usage` | CodexBar（macOS） | CodexBar（macOS）・codeburn の `quota` |
| 無駄の検出と改善案 | **`/insights`** → 深掘りは **prism**（`advise`） | codexray（未成熟。試用扱い） | **codeburn `optimize`**／入れられなければ同梱スクリプト |
| セッション単位の失敗・やり直しの追跡 | prism（`replay`・retry/edit-revert 検出） | 同梱スクリプト（同一コマンド反復・失敗率） | agentsight（eBPF。要 sudo） |
| チーム・組織で継続監視 | Claude Code の OpenTelemetry → Grafana 等 | Codex の `[otel]` 設定 → 同左 | 両方の OTel を同じバックエンドへ |
| インストール不可・オフライン | 本体コマンド＋同梱スクリプト | 同梱スクリプト | 同梱スクリプト |

## 候補の詳細

| 名前 | 対象 | 無駄の検出 | 導入 | ネットワーク・送信 | 注意 |
|---|---|---|---|---|---|
| 本体 `/usage`・`/insights`・`/context` | Claude Code | `/usage` のキャッシュミスと TTL・スキル/サブエージェント/プラグイン/MCP 別の内訳・推奨（`f` で適用）、`/insights` の摩擦分析と CLAUDE.md 提案 | 不要 | `/insights` の分析はモデルを使う | Codex は見ない。[Manage costs effectively](https://code.claude.com/docs/en/costs) |
| [ccusage](https://github.com/ccusage/ccusage)（MIT・約1.98万★） | Claude Code・Codex ほか約20 | なし（数と金額のみ） | `npx ccusage@latest` | 価格を LiteLLM から取得（`--offline` あり）。1日1回の匿名 ping（`DO_NOT_TRACK=1` で停止） | `--json`・`--since`・`--breakdown`・`--instances` |
| [codeburn](https://github.com/getagentseal/codeburn)（MIT・約1.2万★） | 約40ツール | **あり** — 毎ターン再読込・node_modules 等の読込・未使用 MCP/スキル・平均の2倍超のセッション・モデル既定 | `npx codeburn`（Node 22.15+） | 価格取得。デスクトップ/トレイ版は匿名レポートが既定オン | `optimize --apply` は CLAUDE.md・MCP 設定を書き換える（バックアップと undo あり）。`guard` で金額上限フック |
| [prism](https://github.com/jakeefr/prism)（MIT・21★） | Claude Code | **あり（最も細かい）** — CLAUDE.md 再読込コスト・retry/edit-revert・連続失敗・対話コマンドのハング・圧縮での欠落・ルール無視 | `pipx install prism-cc`（Python 3.11+） | なし | 利用者が少ない。`advise --apply` は確認後に書き換え |
| [codexray](https://github.com/dimitriachziger/codexray)（MIT・0★） | Codex | あり — 重複・巨大なツール出力、保持され続ける大きな文脈。20件中3件以上で AGENTS.md 案を出す | git clone ＋ `npm link`（Node 22/24） | なし | コミット数が少なく実績がない。**試用止まり** |
| [tokscale](https://github.com/junhoyeo/tokscale)（約6千★） | 40以上 | なし | `npx tokscale@latest` | 価格取得。`submit` でリーダーボードへ送信（ログイン時のみ） | ライセンス表記が MIT + AGPL-3.0。社用では確認してから |
| [Claude-Code-Usage-Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor)（MIT・約8.8千★） | Claude Code | なし（ペース予測・警告） | `uv tool install claude-monitor` | 既定はローカル | Codex は未対応（将来予定と記載） |
| [CodexBar](https://github.com/steipete/CodexBar)（約2.4万★） | Codex・Claude Code | なし | macOS アプリ | — | README は未精読。macOS 以外では使えない |
| [agentsight](https://github.com/eunomia-bpf/agentsight)（MIT・約820★） | 多数（システムレベル） | 一部（retry・重い呼び出し） | `cargo install agentsight` | `--otel` は任意 | 記録に sudo が要り、**プロンプト本文も取り込む**。監査向け |
| [sniffly](https://github.com/chiphuyen/sniffly)（MIT・約1.3千★） | Claude Code | トークンではなくエラー分析 | `uv tool install sniffly` | 共有は任意でアップロード | 最終更新 2025-08。新しいログ形式に追随しているか未確認 |
| OpenTelemetry | Claude Code・Codex | なし（指標の送出） | 環境変数・`config.toml` | 自前のバックエンドへ送る | 個人の改善より**継続監視**向け。[Claude Code の監視](https://code.claude.com/docs/en/monitoring-usage) |

## 制約で外れるもの

- **インストール不可（社用 PC 等）** → 本体コマンドと同梱スクリプトだけ。npx も「インストール」に当たる環境が多い
- **テレメトリ・外部送信を許さない** → ccusage は `DO_NOT_TRACK=1`＋`--offline`、codeburn はデスクトップ版を避ける、tokscale は `submit` しない。
  prism・codexray・同梱スクリプトは送信しない
- **プロンプト本文を外に出せない** → agentsight の記録と sniffly の共有は使わない
- **Windows** → CodexBar（macOS）・agentsight の記録（Linux eBPF）は外れる
- **ログを書き換える自動適用を許さない** → codeburn `optimize` と prism `advise` は `--apply` なしで提案だけ使う
