# pipeline — コード以外の成果物を、専門エージェントの連鎖で作るパイプライン

Claude Code のサブエージェント・スキル・フックを組み合わせて、図・ドキュメント・レポート・設計書などの
**コード以外の成果物**づくりを、承認ゲート付きの流れ作業に変えるテンプレートです。

```
/task-pipeline <依頼の説明>
 → Phase 1: researcher（素材・規約の調査）
 → Phase 2: requirements-writer（成果物要件） → 🛑 チェックポイント1: 要件承認
 → Phase 3: brief-writer（作業ブリーフ）      → 🛑 チェックポイント2: ブリーフ承認
 → Phase 4: deliverable-builder（作成）
 → Phase 5: final-reviewer（レビュー）        → 🛑 チェックポイント3: 最終レビュー（差し戻し上限3回）
```

人間が判断するのは3つの承認チェックポイントだけで、その間は専門エージェントが自走します。承認点では全文ではなく
10行ほどの要約（決めたこと・受け入れ基準の要点・未解決の質問・置いた仮定・次にすること・全文のパス）を見せ、
`AskUserQuestion` で聞くので、Auto Mode でも人の返事を待ちます。要件・構成の曖昧さは writer を起動する前に
推奨回答つきの質問でまとめて詰めます。途中経過は
`docs/task-pipeline/<slug>/`（status.md / research.md / requirements.md / brief.md）にファイルとして残るので、
セッションが切れても `/task-pipeline 再開 <slug>` で続きから再開できます。いまどのフェーズで、何があなたの承認を待っているかは
[task-band](../task-band/) を入れるとプロンプトの上に1行で出ます。

> **コードの機能開発は [AI-DLC](https://github.com/awslabs/aidlc-workflows) か [obra/superpowers](https://github.com/obra/superpowers) を使ってください**
> （計画・テスト・サブエージェント駆動の実装・レビューまで保守された形で持っているため）。pipeline はそれらが扱わない
> 設計書・手順書・図に絞り、過去の設計書からの型の提案と Word・Excel での納品で差をつけます。

> 本セクションは @sairahul1 氏の記事
> [How to Build a Software Factory with Claude Code That Ships Features While You Sleep](https://x.com/sairahul1/status/2058832033628241931)
> のコンセプトを、コード以外の成果物向けに汎用化した独自実装です（記事のコピーではありません）。

## 専門エージェント

| エージェント | 役割 |
|---|---|
| `researcher` | 既存ドキュメント・データ・過去の成果物・表記規約を調べる（read-only） |
| `requirements-writer` | 依頼を、レビューで検証できる受け入れ基準つきの成果物要件にする（read-only） |
| `brief-writer` | 要件を作業ブリーフ（構成案・作成手順・使用スキル・作成ファイル）にする（read-only） |
| `deliverable-builder` | ブリーフどおりに成果物を作る。**Skill ツール**を持ち、CLAUDE.md の「利用可能なスキル」表で許可された drawio 等を呼べる |
| `final-reviewer` | 成果物を要件・ブリーフと突き合わせ、ギャップを Critical / Important / Minor で報告する（read-only） |
| `design-doc-checker` | 設計書のフェーズ間の矛盾・用語ゆれ・実コードとの乖離を検査する（read-only・design-docs 用） |
| `manual-checker` | マニュアルを8群の検査項目（種類・構成・ステップ・安全と回復・語彙・論理・ライフサイクル・形式別）で検査し、場所と直し方つきで報告する（read-only・manual-write / manual-check 用） |

## スキル

| スキル | 使いどころ |
|---|---|
| `/task-pipeline <依頼>` | 成果物を5工程で作る（入口） |
| `/design-docs [フェーズ] [対象]` | 要件定義・基本設計・詳細設計・DB設計・図表を、フェーズごとに固定した章立てで書く |
| `/manual-write [作りたいマニュアル]` | 業務マニュアル・手順書・runbook・操作マニュアル・チェックリストを、種類と形式を決めて出典つきの原則で書く |
| `/manual-check [パス] [改訂 内容]` | 既存のマニュアルを manual-checker で検査し、選んだ指摘を直して再検査する／変更を反映する |
| `/gate-summary [成果物のパス]` | 承認点で、全文ではなく10行ほどの要約を見せて `AskUserQuestion` で承認を取る。AI-DLC の各ステージの承認では、プラグインを入れるだけでフックが自動で使わせる（下記） |
| `/past-patterns [作りたいもの \| 索引を更新]` | 過去の設計書の索引から、近い型（章立て・書きぶり）を出典つきで最大3つ提案する。索引の作成・更新もする |
| `/verify-fresh [成果物] [完了条件]` | 作業の経緯を知らない `fresh-verifier` に、完了条件を満たさない理由を探させる。AI-DLC など他のワークフローの成果物にも使える |
| `/notes` | 作業中の判断・逸脱・ハマりどころを `implementation-notes.md` に記録し続ける |
| `/pipeline-improve [期間]` | 運用実績（LEARNINGS・実装ノート・差し戻し回数・会話履歴）から失敗シグナルを拾い、エージェント定義・スキルの改善案を出す（明示専用） |
| `/pipeline-setup` | 一式を対象リポジトリに導入する（明示専用） |

### 設計書を書く場合（design-docs）

設計書は「フェーズごとに読者と粒度が違うのに、毎回ゼロから章立てを指示し直す」ことでブレる成果物です。
[`skills/design-docs/SKILL.md`](skills/design-docs/SKILL.md) がその型を供給します。

| フェーズ | 主な読者 | 書く粒度 |
|---|---|---|
| 要件定義 | 発注者・PM | 業務要件・機能要件・非機能要件 |
| 基本設計 | PM・リードエンジニア | システム構成・機能一覧・画面遷移の概要 |
| 詳細設計 | 実装担当エンジニア | 処理フロー・クラス/メソッド・入出力仕様 |
| DB設計 | 実装担当エンジニア | テーブル定義・制約・ER図 |
| 図表 | 全員 | シーケンス図・フローチャート（Mermaid） |

- フェーズ別のエージェントは作らず、`deliverable-builder` に [`references/templates.md`](skills/design-docs/references/templates.md)
  の章立てを渡す（経緯は [`docs/decisions/2026-09-05-design-doc-subagents.md`](../../docs/decisions/2026-09-05-design-doc-subagents.md)）
- フェーズ間の整合だけは `design-doc-checker` が検査する。`final-reviewer`（要件・ブリーフとの照合）とは対象が違うので両方回す
- 用語集は導入先の CLAUDE.md に1か所だけ置く（[`CLAUDE.task.md`](CLAUDE.task.md) の「用語集」節）
- `【要確認】` は人にしか答えられないことだけに立てる。Grep/Glob で確かめられるものはその場で確かめて根拠つきで書く

### マニュアルを書く・直す場合（manual-write / manual-check）

マニュアルが役に立たなくなる原因は、種類が混ざる（手順の途中に経緯や一覧が入る）・読者に合わない・うまくいかなかったときの
ことが書いていない・古いまま直されない、のどれかであることが多い成果物です。`manual-write` と `manual-check` は、
特定の流儀ではなく、公的ガイド・仕様・現場の実践から集めた23の原則（出典つき）に沿って書き・直します。

| 出典 | 主に効いている原則 |
|---|---|
| EPA「Guidance for Preparing SOPs（QA/G-6）」 | 読者（経験の浅い人が監督なしで再現できる詳しさ）・文体・書いた人以外の試走・改訂と定期見直し・廃止 |
| NASA/TM-2016-219421「Designing Flightdeck Procedures」 | 手順の要件（正しい・確実・頑健・回復性）・文章/構成/語彙/数値の指針・チェックリスト（do-list と check-list）・実行可能性と実用性の試験 |
| NUREG-0899 に沿った緊急時操作手順書の作成ガイド | 1ステップ1つの考え・対象と数値の明示・状態に結びつけたきっかけ・条件の書き方・2列形式（期待結果／得られない場合）・注意書きの位置 |
| OASIS DITA 1.3 task トピック | 前提 → 背景 → 手順 → 結果 → 後続作業 の構成、各ステップに操作が必須 |
| Diátaxis | 手順・教育・一覧・解説の4種類を混ぜない |
| Google SRE Workbook | runbook はアラートごとに1項目、呼び出されたときに更新する |
| Flight Safety Foundation「Procedural Drift」 | 手順が使われない原因（無い・入手できない・誤り・現場と合わない・非公式な近道） |
| 運用設計ラボ「ミスを許さない手順書」 | 分岐・再利用・中断が多い作業の構造化（シナリオ／タスク／I/O）。選択肢の一つ |

- 形式は6つ — 基本の手順書・2列形式・runbook・チェックリスト・業務マニュアル・構造化。小さい作業に重い型を強いない
- **書くのは `/manual-write`、直すのは `/manual-check`。** どちらも検査は書き手と別の文脈の `manual-checker` が行う（書いた本人が合格を出さない）。検査項目（8群・約50項目、出典つき）は checker の定義に埋め込んであり、ファイルの読み込み権限に左右されない
- `/manual-check` は 検査 → 直す範囲を選んでもらう → 修正 → 再検査（1回まで）の1往復。意図・判断基準・値・連絡先が読めない箇所は創作せず `【要確認】` にする
- **手順は実行しない。** 人が試走するための計画（書いた人以外・本番以外・前提をわざと崩す試験）を添えて返す
- 根拠の一覧・確認できなかった出典・採否の経緯は [`docs/decisions/2026-10-10-manual-skills.md`](../../docs/decisions/2026-10-10-manual-skills.md)

## AI-DLC の承認点で要約を自動で出す

AI-DLC で進めるとき、毎回 `/gate-summary` を打たなくても承認点で10行ほどの要約が出るよう、pipeline プラグインには
**導入するだけで動くフックが1つ**あります（`hooks/hooks.json`）。覚えることはありません。

1. AI-DLC がステージの成果物を書くと（`Write`・`Edit` の直後）、フックが Claude の文脈に「このステージの承認を聞くときは
   gate-summary の形の要約を出し、全文は貼らない」と短く伝える
2. Claude は承認を聞く直前に要約を出す。AI-DLC v2 が自分の承認ゲート（Approve / Request Changes）を `AskUserQuestion` で
   出すならそれを使い、gate-summary の選択肢は重ねない（質問は1回だけ）
3. 伝えるのは**同じステージのフォルダにつき、あなたが返事をするまで1回だけ**。返事（選択肢を選ぶ・入力する）をすると数え直すので、
   差し戻しで作り直したときや次のステージでは、また伝える

| 置き場 | 対象 | 対象にしないもの |
|---|---|---|
| AI-DLC v2 | `aidlc/spaces/<space>/intents/<記録>/<フェーズ>/<ステージ>/*.md`・`aidlc/spaces/<space>/codekb/<repo>/*.md` | `aidlc-state.md`・`audit/`・`verification/`・`initialization/`・`archive/`・`.aidlc-engine/`・`memory.md`・`*-questions.md` |
| AI-DLC v1 | `aidlc-docs/<フェーズ>/**/*.md` | `aidlc-docs/` 直下（`aidlc-state.md`・`audit.md`）・`*-questions.md` |

- 依存は bash と Python 3（標準ライブラリのみ）。Windows は Git Bash で動く。Python が無い・動かないときは黙って何もしない。
  **bash が無い環境（純 PowerShell）ではこのフックの起動が失敗する**ので、その環境ではプラグインのフックを止めるか、bash を入れる（PowerShell 版は持たない）
- 伝えるのはステージで最初に書いた時点なので、長いステージでは承認を聞くころに文脈の奥へ下がっていることがある。
  また成果物をサブエージェントが書いた場合は、伝わる先がそのサブエージェントになる
- 「もう伝えた」の記録はセッションごとの小さな JSON（`CLAUDE_PLUGIN_DATA` の下、無ければ `~/.claude/pipeline/aidlc-gate/`）。7日で消す
- 承認ゲートを聞かない編集（頼まれた単発の修正など）では、Claude は伝えられた手順を使わない。フックは承認そのものには関わらず、
  Auto Mode でも AI-DLC のゲートは `AskUserQuestion` で返事を待つ

## ファイル構成

```
pipeline/
├── README.md
├── CLAUDE.task.md                           # コピーして使う CLAUDE.md サンプル（出力先・利用可能なスキル・表記規約）
├── .claude-plugin/plugin.json
├── agents/                                  # 8種（researcher / requirements-writer / brief-writer / deliverable-builder / final-reviewer / design-doc-checker / manual-checker / fresh-verifier）
├── skills/
│   ├── task-pipeline/{SKILL.md,references/} # オーケストレーター（5工程）。質問の手順は asking.md
│   ├── gate-summary/SKILL.md                # 承認点の要約と選択肢
│   ├── past-patterns/SKILL.md               # 過去の設計書から型を提案・索引の更新
│   ├── design-docs/{SKILL.md,references/}   # 設計書の章立て（templates.md / consistency.md）
│   ├── manual-write/{SKILL.md,references/}  # マニュアルを書く（templates.md / structured.md / shell-guard.md）
│   ├── manual-check/SKILL.md                # マニュアルを検査して直す（検査項目は manual-checker に埋め込み）
│   ├── notes/SKILL.md                       # 実装ノート
│   ├── verify-fresh/SKILL.md                # 経緯を知らない目での完了検証
│   ├── pipeline-improve/SKILL.md            # 自己改善ループ
│   └── pipeline-setup/{SKILL.md,references/}# 導入（deliverable-mode.md / spec-summary.md / windows.md）
├── tests/test_aidlc_gate.py                 # AI-DLC の要約フックのテスト
├── hooks/
│   ├── hooks.json                           # プラグインとして自動で動くのは AI-DLC の要約フックだけ
│   ├── aidlc-gate-hook.sh, aidlc_gate.py    # AI-DLC のステージ成果物に気づき、承認点の要約を促す
│   ├── block-secrets-commit.{sh,ps1}        # 機密ファイルのコミットをブロック
│   ├── guard-deliverable-writes.{sh,ps1}    # 出力ディレクトリ外への書き込みを ask で確認
│   ├── guard-builder-paths.{sh,ps1}         # ビルダーの担当外パスへの書き込みを exit 2 で拒否（frontmatter から）
│   ├── inject-spec-summary.{sh,ps1}         # SPEC.md の [確定] 要件の目次を SessionStart/SubagentStart で注入
│   └── spec-sync-reminder.{sh,ps1}          # SPEC.md の未同期を知らせる通知
└── setup/settings.json                      # フック配線のサンプル
```

プラグイン導入で自動配信されるのはスキルとエージェント、それに AI-DLC の要約フック（`hooks.json` に載っている1つ）だけです。
CLAUDE.md サンプルとそれ以外のフックはプロジェクトごとの差し替え（出力ディレクトリなど）が前提なので、
`pipeline-setup` が対象リポジトリへコピーしてカスタマイズします。

## セットアップ

### 方式A: プラグインで導入する（推奨）

```
/plugin marketplace add mrkxlia/claude-code-workbench-ja
/plugin install pipeline@workbench-ja
```

新しいセッションを開始して、導入したいリポジトリで `/pipeline:pipeline-setup` を実行します。
出力ディレクトリ・成果物の種類・利用可能なスキルを解析し、**解析結果の承認**を求めて止まったあと、
CLAUDE.md・エージェント・スキル・フック・settings.json を導入します。既存の CLAUDE.md / settings.json は
上書きせずマージを提案します。CLAUDE.md の出力先・ビルダーの担当範囲・フックの許可リストは、
**同じ承認済みデータ**から生成するので食い違いません。

### 方式B: git clone + pipeline-setup

```bash
git clone --depth 1 https://github.com/mrkxlia/claude-code-workbench-ja /tmp/workbench
mkdir -p ~/.claude/skills && cp -r /tmp/workbench/plugins/pipeline/skills/pipeline-setup ~/.claude/skills/
```

導入したいリポジトリで `/pipeline-setup` を実行します。

### git 管理されていないプロジェクト

`/pipeline-setup` が git の有無を判定し、「`git init` の提案 → 断られたら非gitモードで続行」と案内します。
非gitモードでは、機密コミット防止フックが待機状態になり、セットアップの巻き戻しは `.claude/pipeline-backup/` の
バックアップで行います。後から `git init` すれば、その時点から全機能が有効になります。

## 個別スキルを単体で使う（notes など）

`notes`・`verify-fresh` はパイプラインに依存せず単体で使えます。要件を質問で詰めるだけなら
[mattpocock/skills](https://github.com/mattpocock/skills) の `grilling`（`/plugin install mattpocock-skills@mattpocock`）を
直接入れてください。

```bash
git clone --depth 1 https://github.com/mrkxlia/claude-code-workbench-ja /tmp/workbench
mkdir -p ~/.claude/skills
cp -r /tmp/workbench/plugins/pipeline/skills/notes ~/.claude/skills/
```

`pipeline-improve` はパイプラインの運用ログ（`docs/task-pipeline/`）を前提にするため、単体利用には向きません。

## 試運転とチューニング

1. **小さな成果物で試運転する** — 例: `/task-pipeline 認証フローのシーケンス図を drawio で描いて`
2. **3つのチェックポイントを体験する** — 要件承認では受け入れ基準が「レビューで確かめられる文」か、
   ブリーフ承認では構成案と作成ファイルを、最終レビューでは final-reviewer のレポートを見る。
   どのチェックポイントでも「中止」と伝えれば止まる
3. **ルールを足す** — AI が驚くミスをするたびに「CLAUDE.md にルールがあれば防げたか？」を自問する。
   最終レビューで LEARNINGS.md（`docs/task-pipeline/LEARNINGS.md`）の候補が提示され、承認したものだけがルールになる
4. **`/pipeline-improve` を回す** — 数件流したら（または週1回）実行する。エージェント定義とスキル本文そのものの
   改善案を証拠つき diff で出す。適用は人間の承認後で、ハードルール（チェックポイント・機密・越境禁止）を
   弱める提案はしない。毎日回したいときはヘッドレスモード（`claude -p`）を cron で定期実行し、
   提案の書き出しまでに留める

## フックについての補足

- `block-secrets-commit` — `git commit` 直前にステージを検査し、`.env`・`*.key`・`*.pem`・`secrets.json` を exit 2 でブロック
  （`.env.example` 等は許可）。`.git/hooks/pre-commit` にコピーすれば人間の手コミットも守れる
- `guard-deliverable-writes` — 出力ディレクトリ許可リスト（`ALLOWED_PREFIXES`）外への Edit/Write を `ask` で人間確認に回す
- `guard-builder-paths` — `deliverable-builder` の frontmatter から呼ばれ、担当外パスへの書き込みを exit 2 で拒否する
  （そのサブエージェントが動いている間だけ有効。Claude Code 2.1.218 以降は workspace trust の承認後のみ動き、`claude -p` では動かない）
- `inject-spec-summary` / `spec-sync-reminder` — SPEC.md（要件 ID `D-NN`）の要約注入と、未同期の通知。SPEC.md が無ければ素通り
- **Windows**: `.sh` が基本（Git Bash / WSL）。純 PowerShell 向けに UTF-8 BOM 付きの `.ps1` を同梱し、`/pipeline-setup` が
  `command -v bash` で振り分ける（詳細は [`references/windows.md`](skills/pipeline-setup/references/windows.md)）

## 制限事項

- **スキルは文字どおりには「一時停止」できません。** チェックポイントは `AskUserQuestion` で返事を待つ形と、
  「明示的承認まで次フェーズ進行禁止」という強い指示で実現しています。`AskUserQuestion` が無い環境では、
  承認の言葉（「承認」「OK」「進めて」）を明確に伝えてください
- **サブエージェントはサブエージェントを呼べません。** そのため task-pipeline はメインセッションのスキルとして動き、
  そこから各エージェントを順番に起動します
- 既存の図・ドキュメントからの仕様逆引き（SPEC.md の作成）は持ちません。[daishir0/cc-rsg](https://github.com/daishir0/cc-rsg)
  等の外部ツールに委ねます

## 一般的な仕様駆動開発（SDD）との対応

GitHub [spec-kit](https://github.com/github/spec-kit)・Kiro・cc-sdd などは `requirements → design → tasks` を前提にします。
このパイプラインの対応物は次のとおりです。

| 一般的な SDD | このパイプラインの相当物 |
|--------------|--------------------------|
| requirements.md | `requirements.md`（受け入れ基準つき成果物要件） |
| design.md | `brief.md`（作業ブリーフ） |
| tasks.md | Phase の連鎖＋ `status.md`（進行管理） |
| PRD / living spec | `SPEC.md`（完了時に増分更新） |
| spec-tracker（更新漏れ警告） | `spec-sync-reminder` フック |
| spec-validator（成果物と仕様の突合） | `final-reviewer` エージェント |

違いは、(1) 対象を**コード以外の成果物**に絞ったこと（コードは superpowers や上記ツールに任せる）、(2) 各工程を独立した
サブエージェントに分けたこと、(3) `notes` の実装ノートと `SPEC.md` を連動させ「1 Todo = 1 Commit = 1 Spec Update」で
仕様を同期させること、の3点です（参考: [Zenn / Luup Developers](https://zenn.dev/luup_developers/articles/server-jang-20251215)・
[Qiita / kanagawa41 氏](https://qiita.com/kanagawa41/items/ef134490b61b41675e01)）。

## ライセンス・出典

[@sairahul1 氏の記事](https://x.com/sairahul1/status/2058832033628241931)のコンセプト（専門エージェントの連鎖・
3チェックポイント・CLAUDE.md の育て方）に基づく独自実装です。リポジトリの [LICENSE](../../LICENSE)（MIT）に従います。
Phase 2・3 の質問の手順（[`asking.md`](skills/task-pipeline/references/asking.md)）は
[mattpocock/skills](https://github.com/mattpocock/skills) の `grilling`（MIT）の考え方を参考にしています。
