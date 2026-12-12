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

## Deep Research を受けた改修（同日）

既存ツール・本体機能・改善手法の実測根拠・自前か委譲かの4観点で調べ直した（調査レポートはリポジトリ外）。結論は「置き換えずに改修」。

**分かったこと**

- 両エージェントの無駄を検出し、修正の適用と効果の実測まで閉じるツールが出ていた（codeburn `optimize`、optimAIzr）。
  ただし codeburn の設定検査は `~/.claude/` だけで、Codex の AGENTS.md・`config.toml` に処方を出すものは比べた中に無かった
- Claude Code の `/usage` はキャッシュミスの原因・内訳・推奨まで出す。Codex 本体は数字だけで、診断・推奨が無い
- ログ形式の変化で専業ツールも数倍の誤計数を繰り返している（codeburn#1380・#1923、ccusage#950・#1837）。安定した公式スキーマは無い
- 改善策の表に、根拠と食い違う記述があった（「CLAUDE.md に毎回変わる内容があるとキャッシュが壊れる」は誤り。出力を絞るフックは対照比較でコスト増の例がある。
  文脈ファイルへの追記はコストを増やす評価がある）

**決定**

1. 集計は委譲を既定にした（経路 A: codeburn、B: optimAIzr）。同梱スクリプトはインストール不可の経路 C と、Codex の設定への処方・前後比較に使う
2. パーサーの穴を塞いだ: Claude Code の重複除去の鍵を message.id に（requestId 欠けで2〜3倍に数える形を避ける）、`diagnostics.cache_miss_reason` を正とする、
   Codex は `response_id` で全ファイル横断の重複除去（fork・サブエージェントの再生分）。形式の変化の兆候（未知の `type`・CLI の版）を出し、テストを CI に足した
3. 道具の比較表を引き直し、再確認の周期を90日から30日にした。prism・sniffly・codexray は「選ばない」に下げた
4. 改善策の表に根拠の強さ（A〜D）を付け、誤りを直した。C・D の提案は「試して前後比較する」形でだけ出す
5. 変更日の前後比較（`--compare-at`）を足した。改善策の「確かめ方」を実行できる手順にするため

**採らなかったこと**: 単価比で重み付けしたトークン指標。キャッシュ読込の倍率はモデルで違い（0.1倍／0.05倍）、出力単価の比も
ベンダーで違うので、固定の倍率を持つと教訓9と同じ形で古くなる。金額は委譲先と `/usage` に任せ、スキルには「総トークンでコストを語らない」と書いた。

**撤去の条件**: openai/codex#20952（rollout 形式の安定性）・#18469（版つきエクスポート）か、codeburn の `@codeburn/core`（#809）が実現したら、
自前の Codex の読み取りをそちらに移し、このスクリプトから削る。

## 集計スクリプトの組み直し（2026-12-12）

機能を足すたびに1ファイル（約1100行）の中で Claude と Codex の数え方が別々に育ち、同じ判定（失敗直後の同じ呼び出し・大きな出力など）を
2か所で書いていた。挙動を変えずに組み直した。

- ログの読み方だけをエージェントごとに分け（`usagelib/claude.py`・`codex.py`）、どちらも共通の形（`Usage`・`ToolCall`・`Session`）に直す。
  数え方は `aggregate.py` の1か所で、エージェントの違いは `Session` の2つの印（キャッシュミスを推定するか、シェル以外の読み取りツールがあるか）だけで表す
- 閾値とシグナルの規則は `rules.py` に表としてまとめ、出力の `thresholds` もそこから作る（一覧を二重に持たない）
- 入口の `analyze_sessions.py` は引数と出力だけにし、呼び方（`python3 scripts/analyze_sessions.py`）は変えない

確かめ方: 組み直し前のスクリプトの出力を、手元の Claude Code のログの写しと Codex の合成ログで保存し、組み直し後と突き合わせて
（生成時刻と `thresholds` を除き）一致した。組み直しの途中で見つけた次の2点は直した: 再開でコピーされた応答の
`diagnostics.cache_miss_reason` を二重に数えていた、uuid の無い中断の行を2件目から数えていなかった。

## YAGNI での削減（2026-12-12）

組み直しの後、出力と規則を「改善策の表か手順が使っているか」「本体機能が既に出していないか」で見直し、当てはまらないものを削った。

| 削ったもの | 理由 |
|---|---|
| 親ファイルにサブエージェントの行が混ざる旧形式の振り分け | 現行の Claude Code は `subagents/` に分けて書く。既定の30日の範囲に旧形式が入る場面が無い |
| ツールの使い方のうち、利用者による中断・`sleep` での待機・編集直後の読み直し・小さなサブエージェント | 根拠が D で、改善策が「本人に聞く」「頻繁なら」止まり。数えても提案に結びつかない |
| 出力のうち、ブランチ・所要時間・プロジェクト別トークン・発話数の中央値・スクリプトの行数・書き直しの文字数・Codex の再生件数・`--top` | 手順・改善策の表のどこからも参照していない |

前後で残した値は一致した（手元の Claude Code のログの写しと Codex の合成ログで突き合わせ）。出力の項目が減るので version は 0.2.0 にした。

## 人の操作を前提にしない（2026-12-12）

上の削減でキャッシュミスを `/usage` に任せたが、`/usage` は人が打つスラッシュコマンドで、スキルからは実行できない。
「人の操作はできるだけ無くしたい」という利用者の方針に合わないので、キャッシュミスの集計（推定・離席後・有効期間・本体が記録した原因）を戻した。

同じ理由で手順の既定も変えた。集計は同梱スクリプトで承認なしに行い、Step 0 では質問せず既定（無駄を減らす・両方・30日・インストールしない）で進める。
codeburn・optimAIzr への委譲は npx の承認が要るので、金額・修正の自動適用・継続監視を求められたときだけにした（2026-12-10 の「委譲を既定に」を改める）。
インストールと設定変更の前に承認を取る規則は、安全のため残す。

さらに「人が介在するのは判断だけ」に寄せた。ログが見つからないときの場所探し、該当セッションの確認（tool_use の入力だけを見る）、
設定の書き換え、効果の確かめはスキルが行う。人への問いは Step 4 の最後の1回（適用する改善策の複数選択）に集める。
効果の確かめを人が覚えておかなくて済むよう、適用した改善策を `~/.claude/usage-review/applied.jsonl` に記録し、7日後の次回実行で
`--compare-at` を自動で走らせる。改善策の表も、`/clear` など人の操作に頼る案より、スキルが適用できる差分を先に出す形にした。

## Azure 経由の接続に対応する（2026-12-12）

利用者の環境は Azure AI Foundry の API キーで接続している。Claude Code（Microsoft Foundry）でも Codex（Azure OpenAI の `model_provider`）でも、
ローカルのログの形は接続先によらず同じなので、集計はそのまま動く。変えたのは判断の材料と処方だけ:

- 設定の手がかりに接続先を足した（`config.providers`）。Claude Code は `CLAUDE_CODE_USE_FOUNDRY` 等の旗を環境変数と settings.json の `env` から、
  Codex は `model_provider` と、その `base_url` のホストが Azure かどうかだけを見る。キー・リソース名・デプロイ名の値は読まず出さない
- 改善策の表に Foundry 固有の処方を足した。既定のキャッシュ有効期間が5分であること（`ENABLE_PROMPT_CACHING_1H`）、
  小さく速いモデルが指定なしでは主モデルで動くこと（`ANTHROPIC_DEFAULT_HAIKU_MODEL`）、新しいモデルが既定で 1M 文脈で動くこと
- 金額は Azure の請求を正とする。ログのモデル名がデプロイ名だと、名前から単価を引く道具（ccusage 等）は金額を誤る

どちらのエージェントを Azure で使うかは聞いていないので、両方に対応した。出典は [CC 公式 Microsoft Foundry](https://code.claude.com/docs/en/microsoft-foundry)・
[Azure OpenAI で Codex を使う](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/codex)（2026-12-12 取得）。機能追加なので version は 0.3.0 にした。
