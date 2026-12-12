# 道具の選び方 — 目的と制約から本体機能・既存ツールを選ぶ

**確認日: 2026-12-10**。この分野は週単位で新顔が出て、主力ツールも月に何度も数え方を直している。
**確認日から30日を過ぎていたら**、SKILL.md の Step 1 に従って候補を引き直す。
スター数・最終更新は事実として載せるが、採用理由にはしない。ツールが自分で報告する「節約額」は鵜呑みにしない
（出力圧縮フック rtk は自己計測で99.8%節約と出したが、対照比較では低 effort でコストが +7.6%（p=0.004）だった。
JetBrains AI blog 2026-07、一次ページは未取得で検索要約経由）。

## 目次

- 判断の順序
- 早見表（目的 × 対象）
- 経路ごとの使い方（このスキルが読むもの）
- 候補の詳細
- 制約で外れるもの

## 判断の順序

1. **同梱スクリプトで足りるか** — 無駄を見つけるだけなら足りる（人の操作・インストール・承認が要らない）。足りないのは金額・修正の自動適用・
   継続監視で、そのときだけ以下を選ぶ。本体のスラッシュコマンドは人が打つもので、自動では使えない。参考に、Claude Code の `/usage` はキャッシュミスと推定原因・TTL、スキル/サブエージェント/プラグイン/MCP 別の内訳、
   利用の10%以上に関わる行動への推奨（`f` で適用）まで出す（v2.1.251〜2.1.305 で順次追加）。`/insights` は働き方の摩擦の HTML レポート。
   Codex の本体は `/status`・`/usage` で数字を出すが、診断・推奨は無い（[Claude Code costs](https://code.claude.com/docs/en/costs)、
   [Codex slash commands](https://developers.openai.com/codex/cli/slash-commands)）
2. **目的を1つに絞る** — 金額／上限のペース／無駄を見つけて直す／チームで継続監視
3. **制約** — インストール（npx を含む）してよいか、ネットワーク送信を許すか、OS、ライセンス（社内利用か再配布か）
4. **インストールできない** → このスキル同梱の `scripts/analyze_sessions.py`（標準ライブラリのみ・送信なし）
5. **接続先が Azure（Microsoft Foundry・Azure OpenAI）** → 金額は Azure の Cost Management を正とする。ログのモデル名がデプロイ名だと、
   ccusage・codeburn など名前から単価を引く道具は金額を誤るか0にする（トークン数は使える）。本体 `/usage` の金額もモデル名からの見積もりで、
   プラン上限の表示と推奨はサブスクリプション向け。チームの継続監視は OpenTelemetry が接続先によらず使える（[Claude Code costs](https://code.claude.com/docs/en/costs)）

## 早見表（目的 × 対象）

| 目的 | Claude Code だけ | Codex だけ・両方 | インストール不可 |
|---|---|---|---|
| 金額の集計 | `/usage` → ccusage | **ccusage**（`ccusage codex`・`--json`） | 同梱スクリプト（トークン数まで。金額は出さない） |
| 上限に当たるペース | `/usage`・Claude-Code-Usage-Monitor | Codex `/status`・CodexBar（macOS） | 本体コマンドのみ |
| 無駄を見つけて直す | **`/usage` の推奨** → codeburn `optimize` | **codeburn `optimize`**（設定検査は Claude 側のみ）＋ **optimAIzr**（Codex の適用と前後比較も持つ） | **同梱スクリプト**（Codex の設定差分はこのスキルだけが出す） |
| 直したあと効いたか | codeburn（適用後の実測）・optimAIzr `results` | optimAIzr `results --since` | 同梱スクリプト `--compare-at` |
| 個別セッションの深掘り | agentsview・agent-session-inspector | agentsview・agent-session-inspector | 同梱スクリプト（上位セッション） |
| チーム・組織で継続監視 | Claude Code の OpenTelemetry・Analytics API | Codex の `[otel]`・Usage Insights（管理者） | — |

## 経路ごとの使い方（このスキルが読むもの）

| 経路 | 実行するもの | 読むところ |
|---|---|---|
| A. Node 22.15+ があり、導入の承認が取れた | `npx codeburn optimize --format json`、`npx codeburn export -f json` | `optimize` の findings と `summary`（measured と estimated を区別）。`export` は `schema` が `codeburn.export.v3` であることを確かめ、違えば読まずに経路 C へ |
| B. 両方を使い、修正の適用と効果測定まで任せたい | `npx optimaizr`（Node 20.11+）、適用後は `optimaizr results` | テキスト出力の findings（clear waste / likely / up to）。JSON の出力は確認できていない |
| C. インストール不可・送信不可 | `python3 scripts/analyze_sessions.py` | JSON 全体。Codex の設定差分と、両エージェントの並置はどの経路でもこれで出す |

経路 A・B でも、Codex の AGENTS.md・`config.toml` への処方は既存ツールが出さないので、C のスクリプトの `config` と
`codex` の集計を併せて読む。

## 候補の詳細

| 名前 | 対象 | 無駄の検出・提案 | 導入 | 送信・ライセンス | 注意 |
|---|---|---|---|---|---|
| 本体 `/usage`・`/insights`・`/context` | Claude Code | **あり**（上記） | 不要 | `/insights` は実行にトークンを使う | 過去24時間/7日・その端末の履歴のみ |
| [codeburn](https://github.com/getagentseal/codeburn)（MIT・約1.2万★） | 約40ツール | **あり** — `unused-mcp`・`read-edit-ratio`・`build-folder-reads`・`bash-output-cap` 等。A〜F の採点、`--apply` と適用後の実測（worked/partial/no-effect） | `npx codeburn`（Node 22.15+） | 価格取得あり。デスクトップ版は匿名レポートが既定オン | **設定の検査は `~/.claude/` だけ**（[docs/optimize.md](https://github.com/getagentseal/codeburn/blob/main/docs/optimize.md)）。Codex のキャッシュを約3.7倍に数えた不具合（#1380）、圧縮ログ331件の取りこぼし（#1923）は修正済み |
| [optimAIzr](https://github.com/blendbunjaku/optimaizr)（MIT・約260★） | Claude Code・Codex・opencode | **あり** — 金額と確度つき。`apply`/`undo`、`results`（前後比較）、`cases`、`verify` | `npx optimaizr`（Node 20.11+） | 送信なしと明記。`verify` だけ自分の API に送る | 新しい（v0.8 が 2026-10）。`apply` はエージェントの設定を書き換える（`"manageSettings": false` で止まる） |
| [ccusage](https://github.com/ccusage/ccusage)（MIT・約2万★） | 約20エージェント | なし（数と金額） | `npx ccusage@latest` | 1日1回の匿名 ping（`DO_NOT_TRACK=1`・`--offline` で停止） | Codex のサブエージェント再生で最大91倍に数えた不具合（#950）など、fork/spawn まわりの修正が続いている |
| [agent-session-inspector](https://github.com/kishanmundha/agent-session-inspector)（MIT・7★） | 6エージェント | あり — retry ループ・失敗・読み直し・ノイズの多いコマンド・巨大な MCP 応答をセッションの健康スコアに | `npx agent-session-inspector` | 送信なしと明記 | 利用者が少ない |
| [reread](https://github.com/tecyfyai/reread)（MIT・0★） | Claude Code・Codex ほか | キャッシュの読み直しに特化 | `npx reread-cli`（`--json`） | 送信なし | 実績が無い |
| [agentsview](https://github.com/kenn-io/agentsview)（MIT・約6.7千★） | 20以上 | なし（閲覧・検索・集計） | `curl \| bash` か brew。常駐＋Web UI | テレメトリは既定オフ | `report stats --format json`（`schema_version: 1`） |
| [Token Meter](https://github.com/splunk/token-meter)（MIT・約160★） | 8エージェント | 一部 — 使われないツール定義・スキル・MCP | Python 標準ライブラリのみ | 送信なし・loopback | 無導入に近い。未使用の可視化まで |
| [Token Optimizer](https://github.com/alexgreensh/token-optimizer)（約3.3千★） | Claude Code・Codex ほか | あり — 監査と月額の推定、品質採点 | Claude Code プラグイン | 送信なしと明記 | **ライセンスが PolyForm Noncommercial（非 OSI）**。既定で文脈を圧縮する介入型 |
| [tokscale](https://github.com/junhoyeo/tokscale)（約6千★） | 40以上 | なし | `npx tokscale@latest` | `submit` で送信（ログイン時のみ） | ライセンス表記に AGPL-3.0 を含む |
| [Claude-Code-Usage-Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor)（MIT・約8.8千★） | Claude Code | なし（ペース予測） | `uv tool install claude-monitor` | ローカル | 最終更新 2026-07 |
| [CodexBar](https://github.com/steipete/CodexBar)（約2.4万★） | Codex・Claude Code | なし | macOS アプリ | — | macOS 専用 |
| [cost-xray](https://github.com/tigerless-labs/cost-xray)（MIT・約5.4千★） | 両方 | 一部 — システムプロンプト・ツール定義・MCP の実コスト | プロキシを常駐、Codex はローカル CA | 送信なし | 記録は導入後のみ。ログ読みでは見えない要求時の内訳が取れる |
| OpenTelemetry | 両方 | なし（指標の送出） | 環境変数・`config.toml` | 自前のバックエンドへ | 継続監視向け。導入前の過去分は無い |

**更新が止まっている・扱いを下げたもの**: prism（最終更新 2026-06、Claude Code の深掘りは細かいが保守が不明）、
sniffly（2025-08 以降更新なし）、codexray（dimitriachziger、Codex のみ・利用実績なし）。選ばない。

## 制約で外れるもの

- **インストール不可（社用 PC 等）** → 本体コマンドと同梱スクリプト。npx も「インストール」に当たる環境が多い。Python だけ使えるなら Token Meter も候補
- **テレメトリ・外部送信を許さない** → ccusage は `DO_NOT_TRACK=1`＋`--offline`、codeburn はデスクトップ版を避ける、tokscale は `submit` しない
- **プロンプト本文を外に出せない** → 本文を読まない設計のもの（codeburn・optimAIzr・同梱スクリプト）を選ぶ
- **商用・再配布** → Token Optimizer（PolyForm Noncommercial）・tokscale（AGPL を含む表記）はライセンスを確認してから
- **設定の自動書き換えを許さない** → codeburn `--apply`・optimAIzr `apply` を使わず、提案だけ読む
- **Windows** → CodexBar（macOS）は外れる
