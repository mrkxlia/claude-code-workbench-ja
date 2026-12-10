# 改善策の対応表 — シグナルから改善策へ

`scripts/analyze_sessions.py` の `signals` と `config` を、具体的な改善策に結びつける表。
**出典のある改善策だけ**を載せる。出典は [Claude Code: Manage costs effectively](https://code.claude.com/docs/en/costs)（以下「CC 公式」）、
[Codex 設定リファレンス](https://developers.openai.com/codex/config-reference)（以下「Codex 公式」）。確認日 2026-12-10。
閾値はスクリプト冒頭の定数で、経験則であって公式値ではない。

## 目次

- 読み方
- セッションのシグナル
- 全体の傾向
- 設定の静的な手がかり
- 提案しないこと

## 読み方

- シグナルは**手がかり**であって判定ではない。提案の前に、該当セッションの `project`・`top_tools`・`repeated_*` を見て、
  その作業では妥当だった（例: 大きなログを読む調査だった）可能性を先に潰す
- 1件だけのセッションに出たシグナルは「傾向」と呼ばない。**複数セッションで繰り返すもの**から提案する
- 効果の大きさは「トークン上位セッションでの寄与」で順位づける。件数が多くても小さいセッションばかりなら後回し
- **Claude Code だけが対象なら、本体 `/usage` の推奨を先に見る**。同じ問題（キャッシュミス・長い文脈・MCP）をこの表より
  正確に（実際のミス回数・TTL・プラン利用の内訳つきで）出す。この表は `/usage` に無いもの（読み直し・コマンド反復・Codex）を補う

## セッションのシグナル

| シグナル | 何が起きているか | Claude Code での改善策 | Codex での改善策 |
|---|---|---|---|
| `context_bloat` | 1リクエストの入力が大きい（毎ターン、大きな文脈を読み直している） | 無関係な作業の間で `/clear`。続けるなら焦点を指定して `/compact`。CLAUDE.md に「Compact instructions」節（CC 公式） | `/compact`・新しいチャットで切る。`model_auto_compact_token_limit` で自動圧縮を早める（Codex 公式） |
| `long_session` | 1セッションに多数の依頼を積んでいる | タスクの区切りで `/clear`（再開用に先に `/rename`）（CC 公式） | `/new` で区切る |
| `frequent_compaction` | 圧縮が繰り返され、そのたびに要約の再生成と情報の欠落が起きる | 同上。圧縮で落ちて困る情報は CLAUDE.md かファイルに出す | 同上 |
| `large_tool_output` | 1回のツール出力が大きい（テストログ・ビルドログ・巨大ファイル全体） | PreToolUse フックで出力を絞る（公式例はテスト出力を末尾100行にする）。冗長な作業はサブエージェントに渡して要約だけ受け取る（CC 公式） | `tool_output_token_limit` で履歴に残す出力を制限。MCP ツールごとに `mcp_servers.<id>.tools.<tool>.output_token_limit`（Codex 公式） |
| `repeated_read` | 同じファイルを何度も読み直している | 型のある言語ならコードインテリジェンス系プラグイン（定義ジャンプで全文読みを減らす）（CC 公式）。よく読む構造は CLAUDE.md に要点を書く | AGENTS.md に要点・場所を書く |
| `repeated_command` | 同じコマンドの反復（失敗→再実行のループ、ポーリング） | 正しいテスト・ビルドコマンドを CLAUDE.md に書く。堂々巡りの検知は [unstuck](../../../../unstuck/)、同じ指摘の繰り返しは [feedback-rules](../../../../feedback-rules/) | AGENTS.md に正しいコマンドを書く |
| `tool_errors` | ツール失敗率が高い（存在しないパス・壊れた環境・誤ったコマンド）。利用者の拒否（`tool_rejected`）は含めない | `tool_errors_by_tool` の上位ツールを見て、環境（依存の未導入）・CLAUDE.md のコマンドを直す。失敗のたびに文脈が増える | 承認ポリシー・サンドボックス設定と環境を見直す |
| `cache_misses`（Claude Code） | 直前の文脈の大半をキャッシュから読めず、書き直している | `cache_misses_after_idle` が多ければ、キャッシュの有効期間（`cache_ttl` の 5m/1h）を超えて離れたあとの再開。長く離れるなら `/clear` して新しく始める（CC 公式）。離席と無関係なら、CLAUDE.md 等に毎回変わる内容が無いかを見る。いずれも `/usage` の「Prompt cache」行で裏を取る | —（シグナルを出さない） |

## 全体の傾向

| 傾向（`summary`） | 改善策 |
|---|---|
| `cache_hit` が低い（目安 0.7 未満） | CLAUDE.md・システムプロンプトに毎回変わる内容（日付・動的な出力）を入れていないか。`/usage` の「Prompt cache」行で確認（CC 公式） |
| 上位モデルの出力が大半で、`top_tools` が Read/Grep 中心の軽い作業 | 軽い作業は Sonnet、単純なサブエージェントは `model: haiku`、`/effort` を下げる（CC 公式）。Codex は `model_reasoning_effort` を下げる（Codex 公式） |
| `efforts` が `high` 以上に偏る（Codex） | 既定を `medium` 等にし、難しい作業だけ上げる |
| `subagent_token_share` が高い | サブエージェント・エージェントチームのモデルを Sonnet に、チームは小さく、終わったら止める（CC 公式） |
| `tokens_by_day` に突出した日がある | その日のトークン上位セッションを個別に見る（1件の暴走か、作業量の増加か） |

## 設定の静的な手がかり

| `config` の値 | 改善策 |
|---|---|
| CLAUDE.md が約200行を超える | 作業別の指示はスキルへ移す（呼んだときだけ読まれる）（CC 公式） |
| AGENTS.md が大きい | Codex は `project_doc_max_bytes` を超えた分を読まない。要点だけ残し、詳細は別ファイルへ |
| MCP サーバーが多い | 使っていないものを `/mcp` で無効化、CLI（`gh` 等）で足りるものは CLI に（CC 公式）。Codex は `mcp_servers.<id>.enabled = false`（Codex 公式） |

## 提案しないこと

- **品質を落とす節約** — 難しい作業でのモデル・effort の引き下げ、必要な調査の省略。節約は「払ったが要らなかった」分だけを対象にする
- **未計測の効果の断定** — 「〜%削減できる」と書かない。書けるのは「上位セッションのうち何件に該当するか」と、試したあと同じスクリプトで比べる方法まで
- **設定の自動書き換え** — CLAUDE.md・settings・`config.toml` の変更は差分を示して確認を取る
