# 2026-12-10 — トークン消費とセッション傾向の見直しを usage-review プラグインとして実装した決定

## 背景

「Claude Code・Codex のトークン消費やセッション傾向を調べ、改善策を提案する処理」を求められた。条件は2つ。
既存の OSS を調べること、既存があっても場面によって合うものが違うなら**どれが合うかを調べる処理にする**こと。

なお、このリポジトリはかつて `token-usage-tracker` を持っていた（2026-06-15 に別リポジトリへ分割、#47・#56 で参照も削除）。
今回は集計ツールを作り直すのではなく、**既存の道具を選ぶ手順**と、**どの道具も埋めていない隙間**だけを持つ。

## 教訓1（本体・公式・OSS の確認）の適用

2026-12-10 に README と公式ドキュメントを読んで比べた。スター数は記録するが判断材料にしていない。
**この表は判断時点のスナップショット**。現行の比較は `plugins/usage-review/skills/usage-review/references/tool-selection.md` が正本で、こちらは更新しない。

| 調べたもの | 対象 | 無駄の検出 | このプラグインとの関係 |
|---|---|---|---|
| 本体 `/usage`・`/insights`・`/context`（[costs](https://code.claude.com/docs/en/costs)） | Claude Code | `/usage` の推奨、`/insights` の摩擦分析と CLAUDE.md 提案 | **Claude Code だけなら最初に勧める**。Codex は見ない |
| [ccusage](https://github.com/ccusage/ccusage)（約1.98万★） | 約20エージェント | なし | 金額の集計はこちらに任せる。このスクリプトは金額を出さない |
| [codeburn](https://github.com/getagentseal/codeburn)（約1.2万★） | 約40ツール | あり（`optimize`） | 横断で無駄を見る第一候補。Node 22.15+ が要り、デスクトップ版は匿名レポートが既定オン |
| [prism](https://github.com/jakeefr/prism)（21★） | Claude Code | あり（最も細かい） | Claude Code の深掘りはこちら |
| [codexray](https://github.com/dimitriachziger/codexray)（0★） | Codex | あり | 実績が無いので試用扱い |
| [tokscale](https://github.com/junhoyeo/tokscale)（約6千★） | 40以上 | なし | TUI・リーダーボード。ライセンス表記に AGPL-3.0 を含む |
| [Claude-Code-Usage-Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor)（約8.8千★） | Claude Code | なし（上限のペース） | 上限のペースはこちら |
| [agentsight](https://github.com/eunomia-bpf/agentsight)（約820★） | 多数 | 一部 | 要 sudo・プロンプト本文を取り込む。監査向け |
| [sniffly](https://github.com/chiphuyen/sniffly)（約1.3千★） | Claude Code | エラー分析 | 最終更新 2025-08 |
| OpenTelemetry（[Claude Code](https://code.claude.com/docs/en/monitoring-usage)・Codex `[otel]`） | 両方 | なし | チームの継続監視向け |

**結論**: 「どれが合うか」は目的（金額・上限のペース・無駄・継続監視）と制約（インストール・送信・OS）で決まり、
1つで全部を満たすものは無い。ユーザーの「場面で選ぶ処理にしたい」という要望はこの事実と一致したので、
**選定表（確認日つき・90日で引き直す）を正本としてスキルが参照する**形にした。

## 決定1: 選定を手順の第1段にし、本体で足りるときは本体を勧めて終える

教訓10（残す理由は代替より良いこと）に従い、代替で足りる場面ではこのプラグインの集計を使わせない。
Claude Code だけで、インストールに制約が無いなら、`/usage`・`/insights` と prism で足りる。

## 決定2: 集計スクリプトは「横断・無導入・無送信」の隙間だけを埋める

代替より明確に良い点は1つ — **Claude Code と Codex の両方を同じ物差しで並べ、無駄のシグナルまで出すものが、
インストールも送信も無しで動く**こと。codeburn は同等以上の検出を持つが Node 22.15+ の導入が要り、社用 PC で使えないことがある。

作らないもの:

- **金額** — 単価表を持つと必ず古くなる（教訓9 と同じ形の負債）。ccusage・`/usage` に任せる
- **本文の分析** — 摩擦の質的な分析は `/insights` がモデルを使ってやる。このスクリプトは件数・サイズ・名前だけ
- **ダッシュボード・常駐・フック** — 継続監視は OpenTelemetry、常時表示は既存の statusline 系に任せる

## 決定3: 改善策は出典のあるものだけを表にし、閾値は経験則と明記する

シグナルの閾値（巨大出力2万字・長いセッション30発話など）は公式値ではない。スクリプト冒頭の定数に集め、
出力にも `thresholds` として出す。改善策の表は Claude Code・Codex の公式ドキュメントに出典があるものだけを載せた。

## Codex のログ形式で確かめたこと

二次情報の要約では envelope を確認できなかったので、[openai/codex](https://github.com/openai/codex) のソースを直接読んだ（2026-12-10）。

- 1行は `timestamp`・`type`（`session_meta`・`turn_context`・`response_item`・`event_msg`・`compacted`・`token_usage_record` ほか）・`payload`
  （`codex-rs/history/src/lib.rs` の `RolloutLine`、`rollout_payload.rs` の `RolloutItemWire`）
- `TokenUsage` は `input_tokens` が `cached_input_tokens` を含み、`output_tokens` が reasoning を含む
  （`protocol.rs` の `non_cached_input()`・`blended_total()`）
- 新しい版は応答ごとにモデル名つきの `token_usage_record` を書く。古い版は `event_msg` の `token_count`（累積値）だけ。
  両方あるファイルでは前者だけを数える（足すと二重計上）
- 古いログは `.jsonl.zst` に圧縮される（`codex-rs/rollout/src/compression.rs`）。Python 3.14 未満では `zstd` コマンドがあるときだけ読む

## 検証

- Claude Code: この作業セッション自身の transcript（本体とサブエージェント2件）で集計を確認した
- Codex: 実ログが手元に無いため、上の形式どおりのテスト用ログ（旧形式・新形式・同一セッションの重複・壊れた `.zst`）で確認した。
  **実ログでの確認はまだ**。形式の差で値が欠けたら、この節とスクリプトを直す

## 別エージェントのレビューで直したこと（同日）

fresh context のエージェントに差分をレビューさせ、再現できた不具合を直した。

- 想定外の型の行・タイムゾーンなしの日時で全体が例外で止まっていた → 行と値の型を確かめ、ファイル単位でも失敗を `unreadable` に隔離する
- Claude Code の重複除去がファイル単位で、再開で別ファイルにコピーされた応答を二重に数えた → `(message.id, requestId)` を全ファイルで共有する
- 旧形式で親ファイルに混ざったサイドチェーンの行が、親セッションごとサブエージェント扱いにしていた → 行単位で別セッションに振り分ける
- 「5分を超える間隔」をキャッシュ切れとみなしていたが、実ログでは本体セッションの TTL は1時間で、長いツール実行も誤検出した →
  実際のキャッシュミス（直前の文脈の大半を書き直したリクエスト）を数え、TTL は `cache_creation` の 5m/1h から読む
- Codex の失敗を `exec_command_end` か出力からの推定のどちらか一方で数えていた → call_id ごとに合わせ、ツール別に出す。Claude Code は利用者の拒否を失敗から除く
- Codex で新旧の記録形式が混ざったファイルの旧形式分を捨てていた → 最初の `token_usage_record` より前の分を残す
- 規約7: README の道具比較を tool-selection.md へのリンクに置き換え、この記録の表はスナップショットと明記した。
  教訓10: Claude Code だけなら本体 `/usage` がキャッシュミス・内訳・推奨まで出すので、スキルはそれを先に勧める
