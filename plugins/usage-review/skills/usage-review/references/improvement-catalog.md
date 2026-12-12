# 改善策の対応表 — シグナルから改善策へ

`scripts/analyze_sessions.py`（または委譲先ツール）の値を、具体的な改善策に結びつける表。確認日 2026-12-10。
閾値はスクリプト冒頭の定数で、経験則であって公式値ではない。

## 目次

- 読み方
- セッションのシグナル
- ツールの使い方のシグナル
- 全体の傾向
- 設定の静的な手がかり（Codex の処方を含む）
- 提案しないこと

**根拠の強さ**を各行に付ける。提案の順位はこの強さとトークン上位セッションでの寄与で決め、弱い根拠のものは「試して前後比較する」形でしか勧めない。

| 記号 | 意味 |
|---|---|
| **A** | 対照比較のある論文・評価（標本数つき） |
| **B** | 公式ドキュメント・ベンダーの計測 |
| **C** | 再現可能なコミュニティの比較 |
| **D** | 指針・逸話のみ（効果の大きさは不明） |

主な出典: [CC 公式 costs](https://code.claude.com/docs/en/costs)・[CC 公式 prompt caching](https://code.claude.com/docs/en/prompt-caching)・
[Codex 設定リファレンス](https://developers.openai.com/codex/config-reference)・
[The Complexity Trap](https://arxiv.org/abs/2508.21433)（SWE-bench Verified、各モデル n=500）・
[SWE-Pruner](https://arxiv.org/abs/2601.16746)・[Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988)・
[effort の比較](https://arxiv.org/abs/2610.34491)・[Codex の effort 比較](https://arxiv.org/abs/2605.06898)。

## 読み方

- シグナルは**手がかり**であって判定ではない。提案の前に、該当セッションの `project`・`top_tools`・`repeated_*` を見て、
  その作業では妥当だった（例: 大きなログを読む調査だった）可能性を先に潰す
- 1件だけのセッションに出たシグナルは「傾向」と呼ばない。**複数セッションで繰り返すもの**から提案する
- **総トークンでコストを語らない**。コストの大半は入力側（キャッシュ読込を含む）で、出力は1〜3割に過ぎないことが多い（A: effort の比較・
  [arXiv 2604.22750](https://arxiv.org/abs/2604.22750)）。金額が要るなら ccusage・`/usage`・codeburn の値を使う
- **Claude Code だけが対象なら、本体 `/usage` の推奨を先に見る**。キャッシュミスの原因・内訳・推奨を、この表より正確に出す。
  この表は `/usage` に無いもの（読み直し・コマンド反復・Codex・期間をまたぐ前後比較）を補う
- 提案には必ず「確かめ方」を付ける: 変更日を決め、`--compare-at 変更日 --days 7` で `tokens_per_prompt`・失敗率などの前後を比べる

## セッションのシグナル

| シグナル | 根拠 | 何が起きているか | Claude Code での改善策 | Codex での改善策 |
|---|---|---|---|---|
| `large_tool_output`・`context_bloat` | **A** | 大きなツール出力が文脈に残り、毎ターン読み直されている。読み取りがトークンの67〜76%を占めた計測がある（SWE-Pruner） | 古いツール出力を残さないのが最も効く: 直近の観測だけ残すマスキングでコスト約50%減、解決率はほぼ不変（Complexity Trap）。手元でできるのは、無関係な作業の間の `/clear`、焦点を指定した `/compact`、冗長な作業（テスト・ログ）をサブエージェントに渡して要約だけ受け取ること（CC 公式） | `tool_output_token_limit` で履歴に残す出力を制限、MCP ツールごとの `mcp_servers.<id>.tools.<tool>.output_token_limit`、`model_auto_compact_token_limit` で圧縮を早める（Codex 公式） |
| 〃（出力を絞るフック） | **C（反証あり）** | — | PreToolUse フックで出力を切り詰める案は、**前後比較で効果を確かめる条件つきでのみ**勧める。Bash 出力の圧縮フック rtk は対照比較で低 effort のコストを +7.6%（p=0.004）上げた（JetBrains、検索要約経由） | 同左 |
| `long_session`・`frequent_compaction` | **B** | 1セッションに多数の依頼を積み、圧縮のたびに要約の再生成と情報の欠落が起きる | タスクの区切りで `/clear`（再開用に先に `/rename`）（CC 公式） | `/new` で区切る |
| `repeated_read` | **A（傾向）／C（対策）** | 同じファイルの読み直し。高コストな実行に共通する（arXiv 2604.22750） | 大きな型付きコードベースならコードインテリジェンス系プラグイン（読み取り出力 −31〜33%、コスト −3〜14%。CircleCI の小規模比較）。**CLAUDE.md への追記は README に無い情報だけ短く**（下の「設定」行を参照） | AGENTS.md も同じ条件で |
| `repeated_command` | **D** | 同じコマンドの反復（失敗→再実行、ポーリング） | 正しいテスト・ビルドコマンドを CLAUDE.md に1行で。堂々巡りの検知は [unstuck](../../../../unstuck/)、同じ指摘の繰り返しは [feedback-rules](../../../../feedback-rules/) | AGENTS.md に正しいコマンドを1行で |
| `tool_errors` | **D** | 失敗率が高い（存在しないパス・壊れた環境・誤ったコマンド）。利用者の拒否（`tool_rejected`）は含めない | `tool_errors_by_tool` の上位ツールを見て、環境（依存の未導入）やコマンドを直す | 承認ポリシー・サンドボックス設定と環境を見直す |
| `cache_misses`（Claude Code） | **B** | 直前の文脈の大半をキャッシュから読めず、書き直している | `cache_miss_reasons` があればそれを正とする。`cache_misses_after_idle` が多ければ有効期間（`cache_ttl` の 5m/1h）を超えた再開なので、長く離れるなら `/clear` してから新しく始める。離席と無関係なら、**モデル・effort・fast mode の切替、MCP の着脱、キャッシュ指定を剥がすゲートウェイ**を疑う（CC 公式 prompt caching）。CLAUDE.md の途中編集はキャッシュを壊さない（起動時に一度読むだけ） | —（シグナルを出さない） |

## ツールの使い方のシグナル

`habits`（セッション別・エージェント別）と、`summary` の `repeated_inline_scripts`・`recurring_setup`・`small_subagents` を読む。
どれも**候補**であって無駄の判定ではない。前の結果を見てから次を決める読み取りは逐次で正しいし、何をすべきか書いた既存のスクリプトが無ければ
その場で書くのが最短のこともある。根拠はほぼ D なので、**複数セッションで繰り返すものだけ**を「試して前後比較する」形で出す。

| シグナル（`habits` のキー） | 根拠 | 何が起きているか | 改善策 |
|---|---|---|---|
| `inline_scripts`（`inline_script`・`throwaway_script_files`） | **D**（`repeated_inline_scripts` は **B**） | `python3 - <<EOF`・`python -c`・`node -e` やプロジェクト外に書いたスクリプトをその場で実行している。本文は毎回**出力トークン**として生成され、その後の文脈にも残る | 同じハッシュが複数回・複数セッションに出るなら、リポジトリのスクリプトかスキル同梱のスクリプトにする。スキルの同梱スクリプトは実行しても本文が文脈に読み込まれない（B: [Agent Skills の公式説明](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)）。JSON の抜き出しだけなら `jq`、件数なら `wc` 等の既存コマンドで足りないかを先に見る |
| `shell_for_builtin`（Claude Code。`shell_read`・`shell_search`・`shell_find`） | **D** | `cat`・`sed -n`・`grep`・`find` を Bash で実行している（パイプの後ろのしぼり込みは数えない）。専用ツールに比べ、出力の上限・許可の粒度・編集前の読み取りの記録が効かない | `large_tool_output` も出ているときだけ提案する（`Read` の範囲指定・`Grep` の件数上限で出力を絞れる）。実行環境のシステムプロンプトが Bash での読み取りを認めている場合や、パイプで加工している場合は提案しない。Codex はシェルが正規の手段なので数えない |
| `serial_calls`（Claude Code。`serial_read_calls`） | **B（仕組み）／D（大きさ）** | 読み取り専用ツール1つだけの応答が3回以上続いた。応答1回ごとに文脈全体をキャッシュから読み直すので、往復の数だけ入力側のコストがかかる（[CC 公式 prompt caching](https://code.claude.com/docs/en/prompt-caching)） | 互いに依存しない読み取りは1回の応答で同時に呼べる（[並列ツール呼び出し](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)）。依存する読み取りが混ざるので、上位セッションで実際に独立だったかを確かめてから CLAUDE.md への1行を提案する |
| `retry_after_error` | **D** | 失敗した呼び出しを、入力を変えずに直後にもう一度呼んでいる | 原因（環境・権限・パス）を CLAUDE.md・AGENTS.md の1行で先に伝える。堂々巡りが続くなら [unstuck](../../../../unstuck/README.md) |
| `read_after_edit`（Claude Code） | **D** | 編集・書き込みの直後に同じファイルを読み直している。編集の成否はツールの結果で分かる | 頻繁なときだけ提案する。CLAUDE.md に足す行も毎ターンの入力になる（上の AGENTS.md の行、**A**）ので、1行で効くかを前後比較で確かめる |
| `full_rewrite`（Claude Code。`full_rewrite_chars`） | **B（仕組み）** | 既に読んだ・書いたファイルを `Write` で丸ごと書き直している。ファイル全体が**出力トークン**になり、出力の単価は入力の数倍（各社の価格表） | 部分の変更なら `Edit` を使うよう促す。生成し直すのが自然なファイル（生成物・小さな設定）は除く |
| `interrupts` | **D** | 利用者が応答を途中で止めた。方向違いの作業にトークンを払っている | 大きな作業は plan モード（Claude Code）や最初の指示で完了条件・範囲を決める。止めた直後の発話は見ない（本文を出さない方針）ので、本人に心当たりを聞く |
| `polling`（`sleep_calls`・`sleep_seconds`） | **D** | `sleep` を挟んで状態を見に行っている。待つ間も往復のたびに文脈を読み直す | Claude Code はバックグラウンド実行と完了通知、Codex は長い処理を1回のコマンドで待つ形に。CI 待ちなら通知の仕組みを使う |
| `recurring_setup`（`summary`） | **D** | 同じ準備コマンド（`pip install`・`npm ci` 等）が3セッション以上に出る | クラウド環境ならセットアップスクリプト、ローカルなら SessionStart フック・Makefile の1ターゲットに寄せる。CLAUDE.md・AGENTS.md に「準備済み」と書くだけで足りることもある |
| `small_subagents`（`summary`） | **B（仕組み）** | ツール呼び出しが2回以下のサブエージェント。サブエージェントは自分のシステムプロンプトと文脈で起動するので、小さな調べ物では起動の分が上回りうる（[CC 公式 subagents](https://code.claude.com/docs/en/sub-agents)） | 数ファイルの確認は本体で済ませる。並列の調査・大きな出力を本体の文脈から隔離する用途は妥当なので、`subagent_token_share` と合わせて見る |

**見ていないもの**: 利用者の言い直し・訂正（発話の本文を読まないと分からない）、読み取りどうしが本当に独立だったか、
その場のスクリプトが既存のツールで本当に置き換えられたか。最後の2つは、上位セッションの該当箇所を本人と一緒に見て決める。

## 全体の傾向

| 傾向（`summary`） | 根拠 | 改善策 |
|---|---|---|
| 上位モデル・高 effort に偏り、作業は軽い | **A** | effort は low→xhigh で解ける課題のコストが2.5〜5.3倍。**低く始めて検証で失敗したときだけ上げる**と、固定の最高 effort と同等の成果で約2割安い（effort の比較）。Codex CLI では medium→high で解決 +13件に対しコスト +46%（Codex の effort 比較）。Claude Code は `/effort`・`/model`、単純なサブエージェントは `model: haiku`（CC 公式）。Codex は `model_reasoning_effort` |
| `subagent_token_share` が高い | **B** | サブエージェントが総トークンを減らすという対照実験は無い。エージェントチームは plan モードで通常の約7倍（CC 公式）。チームは小さく、Sonnet で、終わったら止める |
| `tokens_by_day_utc` に突出した日がある | **D** | その日の上位セッションを個別に見る。同じ課題でも実行ごとに最大30倍ぶれる（arXiv 2604.22750）ので、1日だけの突出で結論を出さない |

## 設定の静的な手がかり（Codex の処方を含む）

Codex 本体は推奨を出さず、比べた既存ツールも Codex の設定には処方を出さない。**ここがこのスキルの差別化点**なので、
`config.codex_config` の値と照らして `config.toml` の差分案まで書く。

| `config` の値 | 根拠 | 改善策 |
|---|---|---|
| CLAUDE.md・AGENTS.md が大きい | **A** | 文脈ファイルは成功率をほぼ上げず、コストを増やす（LLM 生成で +20〜23%、人手でも最大 +19%。Evaluating AGENTS.md）。**README・コードから分かることは消し、そこに無い情報（ビルド・テストの正しいコマンド、触ってはいけない場所）だけ残す**。Claude Code は約200行以内、作業別の指示はスキルへ（CC 公式） |
| AGENTS.md が `project_doc_max_bytes`（未設定なら 32 KiB。openai/codex のソースの既定値）に近い・超える | **B** | 超えた分は読まれない。上と同じく削る。上げるのは最後の手段 |
| `codex_config` に `tool_output_token_limit` が無く、`large_tool_output` が出ている | **B** | `tool_output_token_limit = <値>` の差分案を出す。値は上位セッションの出力サイズを見て決め、前後比較で確かめる |
| `codex_config` に `model_auto_compact_token_limit` が無く、`context_bloat` が出ている | **B** | 自動圧縮の閾値を下げる差分案。圧縮は情報を落とすので、`frequent_compaction` が出ているなら逆効果になりうると添える |
| `codex_config.model_reasoning_effort` が `high` 以上で、作業が軽い | **A** | 既定を `medium` にし、難しい作業だけ上げる（上の effort の行） |
| MCP サーバーが多い | **B** | 使っていないものを `/mcp` で無効化、CLI で足りるものは CLI に（CC 公式）。Codex は `mcp_servers.<id>.enabled = false`（Codex 公式）。Claude Code はツール定義の遅延読み込み（tool search）が既定になり、定義の常駐コストは下がっている |

## 提案しないこと

- **品質を落とす節約** — 難しい作業でのモデル・effort の引き下げ、必要な調査の省略。節約は「払ったが要らなかった」分だけを対象にする
- **未計測の効果の断定** — 「〜%削減できる」と書かない。書けるのは根拠の論文・計測の値（条件つき）と、手元での前後比較の方法まで
- **ツールの自己申告の節約額をそのまま信じること** — 委譲先の「measured」が何と比べた値かを確かめる
- **設定の自動書き換え** — CLAUDE.md・AGENTS.md・settings・`config.toml` の変更は差分を示して確認を取る
