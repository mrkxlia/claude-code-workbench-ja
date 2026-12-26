# claude-code-workbench-ja — Claude Code リソース・テンプレート集

Claude Code をより快適に使うためのプラグイン・テンプレート・ベストプラクティスをまとめたリポジトリです。
各プラグインは独立しているので、必要なものだけ入れてください（入れすぎるとスキルの説明が文脈から省かれます）。

> この README は「何を入れるか」を決めるための索引です。使い方・設計・コピー導入の手順は各プラグインの README にだけ書いています。

## 導入

```
/plugin marketplace add mrkxlia/claude-code-workbench-ja
/plugin install <プラグイン名>@workbench-ja
```

マーケットプレイスが使えない環境では `git clone --depth 1 https://github.com/mrkxlia/claude-code-workbench-ja` して、
各プラグイン README の手順でコピーします。

## はじめに: どこから始める？

1. **何を作るかで土台を選ぶ**
   - コードで機能開発する → [AI-DLC](https://github.com/awslabs/aidlc-workflows)（レビューとセンサーを有効にして使う）。
     小さな機能なら [obra/superpowers](https://github.com/obra/superpowers)。このリポジトリには同等品を置かない
     — いちばん簡単な使い方は [図つきの手引き](docs/aidlc/)

     [![AI-DLC のいちばん簡単な使い方](docs/aidlc/how-to-use.svg)](docs/aidlc/)

   - 図・ドキュメント・レポート・設計書・マニュアルを作る → `pipeline` の `/pipeline:pipeline-setup`
2. **既存リポジトリなら、先に現状を仕様化する（推奨）** — [daishir0/cc-rsg](https://github.com/daishir0/cc-rsg) 等で `SPEC.md` を逆引きしてから導入する。
   大きなリポジトリ（モノレポ・数十万行以上）は先に公式 [Monorepos and large repos](https://code.claude.com/docs/en/large-codebases) で足場を整える。
3. それ以外のプラグインは、いつ追加してもよい。

## プラグイン一覧

「自動」欄は、導入するだけで常時発火するフックの有無です（それ以外はスキル・エージェントを頼んだときだけ動く）。

| プラグイン | 何をするか | 主な入口 | 自動 |
|---|---|---|---|
| [pipeline](plugins/pipeline/) | コード以外の成果物を、調査→要件→ブリーフ→作成→レビューのエージェント連鎖と3つの承認点で作る。承認点の要約、過去の設計書からの型の提案、設計書・マニュアル用のスキル、経緯を知らない目での完了検証も同梱 | `/pipeline-setup`・`/task-pipeline`・`/gate-summary`・`/past-patterns`・`/design-docs`・`/manual-write`・`/manual-check`・`/verify-fresh` | なし（フックは pipeline-setup が導入先へコピー: 機密コミット防止・書き込みガード・SPEC 注入・更新漏れ通知） |
| [bookshelf](plugins/bookshelf/) | 保存した記事の題名を開始時に渡し、関係する作業を頼んだときに Claude が「前に保存したこの記事が効く」と知らせて使う。記事が増えても追加の作業は要らない | （頼むだけ） | あり（開始時に題名の一覧を渡す。置き場が未設定なら素通り） |
| [cli-bridge](plugins/cli-bridge/) | 外部の AI コーディング CLI（Codex・Kiro）に read-only で相談・レビューを任せる | `/codex-ask`・`/kiro-ask`・`/kiro-review` | なし（プラン前レビューは手動配線の opt-in） |
| [agent-review-panel](plugins/agent-review-panel/) | 複数ペルソナの敵対的パネルレビュー（ブラインド並列→相互批判→統合）。`deep`・`codex`・`kiro` で拡張 | `/review-panel` | なし |
| [adoption-review](plugins/adoption-review/) | 外部の技術・OSS・論文・ポストを Web の一次情報から敵対的に評価し、採用可否を判定する | `/adoption-review` | なし |
| [feedback-rules](plugins/feedback-rules/) | 指摘を1指摘1ファイルで残し、指摘回数で warn → ask → deny と強制力を上げる | `/feedback-rule`・`/feedback-audit`・`/feedback-setup` | あり（ルールが無い間は素通り） |
| [learning-coach](plugins/learning-coach/) | Claude を教師役にして、変更や設計判断を人間が説明できるまで教える | `/deep-understand` | なし |
| [task-band](plugins/task-band/) | プロンプトの上に、タスクの進捗と task-pipeline のフェーズ・承認待ちを1行で出す mod（トークン0） | `/task-band` | あり |
| [usage-review](plugins/usage-review/) | Claude Code・Codex のログからトークン消費とセッション傾向を集計し、出典つきの改善策を出す。目的と制約に合う既存ツール（本体 `/usage`・ccusage・codeburn・prism 等）も選ぶ | `/usage-review` | なし |
| [pickup](plugins/pickup/) | 中断した作業に5分で戻る3行の再開メモ。開いたときに前回の「いまどこ・次の一歩」を最初に出し、止まっている作業を全プロジェクト分並べる | `/pickup:pause`・`/pickup:pickup` | あり（開始時に表示・古いメモの書き直しを促す） |

## このリポジトリが持たないもの

本体・公式プラグイン・著名 OSS で足りるものは作りません（[`docs/lessons.md`](docs/lessons.md) の教訓1）。

| やりたいこと | 使うもの |
|---|---|
| コードの機能開発を end-to-end で | [obra/superpowers](https://github.com/obra/superpowers) |
| Codex にレビュー・実装を委譲する | 公式 [openai/codex-plugin-cc](https://github.com/openai/codex-plugin-cc) |
| 要件を質問で詰める（単体で） | [mattpocock/skills](https://github.com/mattpocock/skills) の `grilling` |
| 既存コード・成果物から仕様を逆引きする | [cc-rsg](https://github.com/daishir0/cc-rsg) 等 |
| 完了条件まで自律で回す | 本体の `/goal` |
| 作る→検査→直すの反復 | [sdsrss/loop_eng](https://github.com/sdsrss/loop_eng)・本体の `/goal` |
| PR の作成から CI の修正まで | 公式 `commit-commands`・本体の `/autofix-pr` |
| CLAUDE.md の雛形・整理 | 本体の `/init`・公式 `claude-md-management` |
| 古くなった指示の整理 | 本体の `/doctor`・`/doctor prompt-audit` |
| サブエージェントの木をペインで見る | [Charlie0113-T/claude-agent-flow](https://github.com/Charlie0113-T/claude-agent-flow) |
| 堂々巡りの検知と抜け出し | [sniperunder123/unstuck](https://github.com/sniperunder123/unstuck) |
| AWS の設計を全項目で評価する | AWS 公式 [aws/agent-toolkit-for-aws](https://github.com/aws/agent-toolkit-for-aws) の `aws-well-architected-review`（`aws-core` はフックと MCP サーバーも入れるので、スキルのフォルダだけをコピーする） |
| Active Directory を点検・強化する | [ranilojohn/claude-blue](https://github.com/ranilojohn/claude-blue) の `defensive-ad-hardening` |
| 設計判断の記録（ADR）・非機能要件・監視設計・切り替え計画 | [mamezou/mamezou-agent-kit](https://github.com/mamezou/mamezou-agent-kit) の `adr-writer`・`nfr-writer`・`observability-design`・`cutover-plan`（プラグインごとだとスキルの説明が約1.3万字増えるので、要るスキルのフォルダだけをコピーする） |
| AI が書く日本語を整える・直したときに数値や否定が変わっていないか確かめる | [AnIT012/nihongo](https://github.com/AnIT012/nihongo) |
| トークンの金額集計・上限のペース表示 | 本体の `/usage`・[ccusage](https://github.com/ccusage/ccusage)（選び方は usage-review） |

## その他のディレクトリ

- [`docs/`](docs/) — 決定記録・教訓・スキルの書き方・eval・AI-DLC の使い方

Claude Code のテーマから外れるものは別リポジトリに分けています:
[power-automate-azure-foundry](https://github.com/mrkxlia/power-automate-azure-foundry)（Power Automate から Azure AI Foundry の GPT を呼ぶサンプル）。

## ライセンス・出典

[MIT License](LICENSE)。外部の成果物を参考にしたプラグインは、帰属を各 README に記載しています。

| 対象 | 参考元 | 扱い |
|---|---|---|
| [pipeline](plugins/pipeline/) | [How to Build a Software Factory with Claude Code（@sairahul1 氏）](https://x.com/sairahul1/status/2058832033628241931) | コンセプトをコード以外の成果物へ汎用化した独自実装 |
| [cli-bridge](plugins/cli-bridge/) | [eddiearc/codex-delegator](https://github.com/eddiearc/codex-delegator)・[hamelsmu/claude-review-loop](https://github.com/hamelsmu/claude-review-loop)・[OpenAI Codex CLI ドキュメント](https://developers.openai.com/codex/) | コンセプトを参考にした独自実装 |
| [agent-review-panel](plugins/agent-review-panel/) | [wan-huiyan/agent-review-panel](https://github.com/wan-huiyan/agent-review-panel)・[makinux/adversarial-panel](https://github.com/makinux/adversarial-panel) | コンセプトを参考にした独自実装 |
| [learning-coach](plugins/learning-coach/) | 2026-08-11 に共有された Anthropic メンバーの「仕事の学習用プロンプト」 | 規範をスキル規約に載せ替えた独自実装 |
