# pipeline — 成果物を、人の承認を挟みながら段階で作るパイプライン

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

### 人に見せる資料（スライド・説明資料・提案）

同じ `/task-pipeline` に頼むと、図や設計書とは別の段階で進みます。最初のすり合わせと話の流れに手をかけ、
**AI のレビューを通った物だけ**を見せます。見せる画面は、決めることが1つだけです。

```
1 すり合わせ → 2a 話の流れ → 2b 見本 → 3 材料（数字と出典） → 4 全体 → 5 仕上げ
```

| 深さ（読む人から AI が選ぶ。変えられる） | 読む人 | 質問の上限 | あなたが見る回数 |
|---|---|---|---|
| 軽い | 一緒に進める人・自分 | 4問 | 2回 |
| 標準 | 頼む相手・あとから読む人 | 8問 | 2回 |
| 念入り | 決める人 | 12問 | 4回 |

- 分からないことは止まらずに【仮】で進み、どの項目をどう扱ったかを1枚のまとめに残す
- 反対する役・漏れを探す役・出典や数字を確かめる役は、[cli-bridge](../cli-bridge/) の `codex-ask` があれば Codex が受け持つ
  （**資料の中身が Codex に送られる**。送りたくなければ CLAUDE.md に「資料を外部へ送らない」と書く）。無くても最後まで進み、「別のモデルでは見ていない」と表示する
- 同じ重い指摘が2回続くか、段階ごとの回数の上限に届いたら、完成と言わずに残った指摘を見せて止まる
- スライドは、作る前に全部の枚の下描き（番号・題・図のだいたいの形）を、話の流れの画面で一緒に見せる。「2枚目は表がいい」のように言えば直る。見る回数は増えない
- 念入りでは、聞かれそうなことと答えを5つまで、話すメモに書く
- 話の流れを見てから言いたいことが変わったら、前の版を残し、変わった項目に関わる枚だけを直す（見る回数は、戻りが無いときの数）
- 会社の PowerPoint テンプレートを使える。最初のスライドで1回だけ場所を聞き、自分用の `~/.claude/CLAUDE.md` に1行で残す。次からは聞かずに使い、
  `.pptx` で出す。変えるときはその行を直すか「テンプレートを変えて」と頼む（プロジェクトの外のファイルなので、Claude Code が読み書きの許可を求めることがある）
- アーキテクチャ図などは draw.io で作り、元の `.drawio` を残して PNG を貼る。draw.io 公式の [`drawio` プラグイン](https://github.com/jgraph/drawio-mcp)
  （AGPL-3.0。同梱していない）と draw.io のデスクトップ版を使う。無ければ図の場所を空けて進み、仕上げの画面で知らせる
- 仕上げの前に、中身の無い言葉（適切に・様々な など）を直す。数字や言い切りの強さが変わっていないかをスクリプトで確かめ、前と後の違いに色を付けた HTML を残す。
  [`nihongo`](https://github.com/AnIT012/nihongo)（MIT。同梱していない）が入っていれば、それで直す
- 画面で頼んだ直しは `~/.claude/task-pipeline-fixes.md`（プロジェクトの外）にたまり、次の最初の案に使う。消したい行は手で消せる
- AWS の [Spec-Driven Presentation Maker](https://github.com/aws-samples/sample-spec-driven-presentation-maker)（MIT-0。同梱していない）がつながっていれば、PowerPoint を作る候補にする
- 段階・立場・止まる場所の決まりは [`presentation.md`](skills/task-pipeline/references/presentation.md)。スライドの文字・色・グラフの決まりは [`slide-look.md`](skills/task-pipeline/references/slide-look.md)

### 調査（決めるため・知るため）

「どのツールにするか決めたいので調べて比べて」のように頼むと、調査用の4段で進みます。

```
1 問いを絞る → 2 広く探す → 3 元の情報で確かめる → 4 結論（予想／分かったこと／だから）
```

| 調査 | あなたが見る回数 |
|---|---|
| 何かを決める | 2回（1と4） |
| 知りたいだけ | 1回（4） |
| 答えが1つに決まる質問 | この流れを使わず、すぐ答える |

- 始める前に、予想と「何が見つかれば予想がひっくり返るか」を書く。結論には、資料どうしの食い違いと、分からなかったことも出す
- 候補を選ぶ調査では、候補ごとに「採用・見送り・保留」を選べる
- [`japanese-tech-writing`](https://gist.github.com/k16shikano/fd287c3133457c4fd8f5601d34aa817d)（同梱していない）が入っていれば、報告書の文を直すときに使う
- 見る回数などの決まりは [`research.md`](skills/task-pipeline/references/research.md)

### コードの変更

「この画面に検索を付けて」「二重に登録される不具合を直して」のように頼むと、`/code-flow` が AI-DLC の前と後を受け持ちます。

```
0 古いコードを読む（要るときだけ） → 1 頼むメモ → 2 要件と設計 → 3 実装とテスト → 4 動かして読み直す → 5 結果
                                                  └──── AI-DLC が受け持つ ────┘
```

| 変更 | AI-DLC の進め方 | あなたがしっかり読む所 |
|---|---|---|
| ふだん | `express` | 2か所（メモ・結果） |
| 戻しにくい変更（データの形・権限・お金の計算・外への通知など） | `classic` | 3か所（メモ・設計・結果） |

- メモは、成功の条件・してはいけないこと・確かめ方・あなたの予想の4行。予想は AI が書かず、「分からない」でもよい。結果でその予想と比べる
- **AI-DLC 自身の承認は別に残る。** ステージごとに要約と承認の質問が出る。設計のほかは、メモと違う所が無ければ承認でよい。仮の小さな題材では、`express` で4回、`classic` で質問も入れて16回出た
- 結果の前に、実際に動かして確かめ、`/code-review` を必ず通す。画面は Chrome（`claude --chrome`）か Playwright で見る
- [AI-DLC](https://github.com/awslabs/aidlc-workflows) は別に入れておく（入っていなければ、メモを作って止まる）。導入は [手引き](../../docs/aidlc/README.md)
- 仕様書の無い古いコードでは、[Reverse Spec Flow](https://github.com/aws-samples/sample-reverse-spec-flow) を先に使うかを聞く。起こした仕様書は公開の場所に置かない
- `/pipeline-setup` は要らない

> **要件・設計・実装そのものは [AI-DLC](https://github.com/awslabs/aidlc-workflows) か [obra/superpowers](https://github.com/obra/superpowers) に任せます**
> （計画・テスト・サブエージェント駆動の実装・レビューまで保守された形で持っているため）。pipeline はその前後と、それらが扱わない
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
| `fresh-verifier` | 作業の経緯を知らないまま、完了条件を満たさない理由を探す（read-only・verify-fresh 用） |
| `stance-reviewer` | 人に見せる資料を、渡された立場（読む人・反対する役・初めて読む人など）から読み、重い指摘と軽い指摘に分ける（read-only・人に見せる資料用） |
| `manual-checker` | マニュアルを8群の検査項目（種類・構成・ステップ・安全と回復・語彙・論理・ライフサイクル・形式別）で検査し、場所と直し方つきで報告する（read-only・manual-write / manual-check 用） |

## スキル

| スキル | 使いどころ |
|---|---|
| `/task-pipeline <依頼>` | 成果物を5工程で作る。スライドや説明資料、調査は専用の段階で進める（入口） |
| `/code-flow [足したい機能・直したい不具合]` | コードの変更を、頼むメモ → AI-DLC → 動作確認とレビュー → 結果の順に進める |
| `/storyline [資料の説明]` | スライドや説明資料の話の流れ（1枚1主張と根拠）だけを、読む人が知りたい順に作る |
| `/design-docs [フェーズ] [対象]` | 要件定義・基本設計・詳細設計・DB設計・図表を、フェーズごとに固定した章立てで書く |
| `/manual-write [作りたいマニュアル]` | 業務マニュアル・手順書・runbook・操作マニュアル・チェックリストを、種類と形式を決めて出典つきの原則で書く |
| `/manual-check [パス] [改訂 内容]` | 既存のマニュアルを manual-checker で検査し、選んだ指摘を直して再検査する／変更を反映する |
| `/gate-summary [成果物のパス]` | 承認点で、全文ではなく10行ほどの要約を見せて `AskUserQuestion` で承認を取る。AI-DLC v2 は自分で要約を出すので重ねない（項目を足すルールの例は SKILL.md） |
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

## ファイル構成

```
pipeline/
├── README.md
├── CLAUDE.task.md                           # コピーして使う CLAUDE.md サンプル（出力先・利用可能なスキル・表記規約）
├── .claude-plugin/plugin.json
├── agents/                                  # 上の「専門エージェント」の9種
├── skills/
│   ├── task-pipeline/{SKILL.md,references/,scripts/} # オーケストレーター（5工程）。人に見せる資料は presentation.md、調査は research.md、文の直しは wording.md と wording_diff.py
│   ├── storyline/SKILL.md                   # 話の流れを作る
│   ├── gate-summary/SKILL.md                # 承認点の要約と選択肢
│   ├── past-patterns/SKILL.md               # 過去の設計書から型を提案・索引の更新
│   ├── design-docs/{SKILL.md,references/}   # 設計書の章立て（templates.md / consistency.md）
│   ├── manual-write/{SKILL.md,references/}  # マニュアルを書く（templates.md / structured.md / shell-guard.md）
│   ├── manual-check/SKILL.md                # マニュアルを検査して直す（検査項目は manual-checker に埋め込み）
│   ├── notes/SKILL.md                       # 実装ノート
│   ├── verify-fresh/SKILL.md                # 経緯を知らない目での完了検証
│   ├── pipeline-improve/SKILL.md            # 自己改善ループ
│   └── pipeline-setup/{SKILL.md,references/}# 導入（deliverable-mode.md / spec-summary.md / windows.md）
├── hooks/
│   ├── block-secrets-commit.{sh,ps1}        # 機密ファイルのコミットをブロック
│   ├── guard-deliverable-writes.{sh,ps1}    # 出力ディレクトリ外への書き込みを ask で確認
│   ├── guard-builder-paths.{sh,ps1}         # ビルダーの担当外パスへの書き込みを exit 2 で拒否（frontmatter から）
│   ├── inject-spec-summary.{sh,ps1}         # SPEC.md の [確定] 要件の目次を SessionStart/SubagentStart で注入
│   └── spec-sync-reminder.{sh,ps1}          # SPEC.md の未同期を知らせる通知
├── tests/                                   # wording_diff.py のテスト
└── setup/settings.json                      # フック配線のサンプル
```

プラグイン導入で自動配信されるのはスキルとエージェントです。CLAUDE.md サンプル・フックはプロジェクトごとの
差し替え（出力ディレクトリなど）が前提なので、`pipeline-setup` が対象リポジトリへコピーしてカスタマイズします。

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

このプラグインは、リポジトリの [LICENSE](../../LICENSE)（MIT）に従います。
次の記事・発表・道具から多くを学びました。公開してくださった皆さんに感謝します。

- **考え方だけ** — 文章・図・プロンプト・コードは入れず、自分たちの言葉で書き直した物
- **呼ぶだけ** — 同梱も導入もせず、使う人が別に入れていれば呼ぶ物。使うときは、それぞれのライセンスに従ってください

### 道具・スキル

ライセンスは、特に書いた物を除き 2027-01-02 に元のページで確かめました。

| 名前 | 作った人 | 使い方 | 使った所 | ライセンス |
|---|---|---|---|---|
| [mattpocock/skills](https://github.com/mattpocock/skills) の `grilling`・`grill-with-docs`（[投稿](https://x.com/uehaj/status/2096132044212650269)） | Matt Pocock | 考え方だけ | `asking.md`・`code-flow`（判断の記録を残す目安） | MIT, Copyright (c) 2026 Matt Pocock |
| [AI-DLC](https://github.com/awslabs/aidlc-workflows) | awslabs | 呼ぶだけ。考え方も | `code-flow`・`presentation.md`・`asking.md` | MIT-0 |
| [Reverse Spec Flow](https://github.com/aws-samples/sample-reverse-spec-flow)（[紹介](https://aws.amazon.com/jp/blogs/news/aidm-introducing-reverse-spec-flow/)） | aws-samples | 呼ぶだけ | `code-flow` | MIT-0 |
| [naruhodo](https://github.com/nobunosuke/naruhodo) | nobunosuke | 考え方だけ | `slide-look.md`・`gate-summary` | MIT, Copyright (c) 2026 nobunosuke |
| [draw.io 公式の drawio プラグイン](https://github.com/jgraph/drawio-mcp) | jgraph | 呼ぶだけ | `presentation.md` | AGPL-3.0-only |
| [review-wizard](https://zenn.dev/uehaj/articles/claude-code-review-wizard-plugin) | uehaj | 呼ぶだけ | `gate-summary` | MIT |
| [nihongo](https://github.com/AnIT012/nihongo) | AnIT012 | 呼ぶだけ | `wording.md` | MIT, Copyright (c) 2026 AnIT012 |
| [japanese-tech-writing](https://gist.github.com/k16shikano/fd287c3133457c4fd8f5601d34aa817d) | k16shikano | 呼ぶだけ。推測の扱いは考え方も | `wording.md` | Unlicense と記載（全文は未確認） |
| [Spec-Driven Presentation Maker](https://github.com/aws-samples/sample-spec-driven-presentation-maker) | aws-samples | 呼ぶだけ | `presentation.md` | MIT-0（NOTICE あり） |

### 記事・発表・本（どれも考え方だけ）

再利用の許可は見つからなかったので、文章や図は使っていません。

| 名前 | 作った人 | 使った所 |
|---|---|---|
| [How to Build a Software Factory with Claude Code](https://x.com/sairahul1/status/2058832033628241931) | @sairahul1 | `task-pipeline`（専門エージェントの連鎖・3つの承認点・CLAUDE.md の育て方） |
| [Sonnet で成果を出す設計と実践](https://speakerdeck.com/kintotechdev/sonnet-de-seika-o-dasu-sekkei-to-jissen) | KINTO テクノロジーズ | `task-pipeline` |
| [質問に詰まったら分ける](https://tech.algomatic.jp/entry/2026/08/31/185832) | Algomatic | `asking.md` |
| [資料のストーリーライン](https://note.com/yusuke_motoyama/n/n512eaf54cbb9) | yusuke_motoyama | `presentation.md`・`asking.md` |
| [説明の型](https://x.com/fujikururi/status/2138808550512320698) | @fujikururi | `storyline` |
| [AI で資料を作る記事](https://x.com/uchita_success/status/2138942834027982963) | @uchita_success | `slide-look.md`・`stances.md`・`presentation.md`・`gate-summary`・`research.md` |
| [スライド作りのプロンプトの記事](https://x.com/uchita_success/status/2138255043925327944) | @uchita_success | `storyline`・`presentation.md`・`gate-summary` |
| [Claude っぽいスライドを避ける](https://qiita.com/nuco_d/items/b279477cbcdbe5921abd) | nuco_d | `presentation.md`・`slide-look.md` |
| [学術情報デザインの本](https://web.cshe.nagoya-u.ac.jp/publication/handbook/img/design_fundation.pdf) | 名古屋大学 | `slide-look.md` |
| AI で失敗しがちな HTML（[投稿](https://x.com/clockmaker/status/2129126392529084729)・[発表資料](https://speakerdeck.com/clockmaker/261205-ai-slop)） | clockmaker | `slide-look.md` |
| 目が滑る AI の文章（[投稿](https://x.com/koder_dev/status/2132053667423605107)・[記事](https://developers.freee.co.jp/entry/freee-qa-advent-calendar2026-day9)） | @koder_dev・freee | `wording.md` |
| Copilot で認知負荷を減らす（[投稿](https://x.com/yuyanz_/status/2130293143606325478)・[記事](https://qiita.com/yuyanz/items/c6b957ed738457b2057e)） | yuyanz | `wording.md`・`wording_diff.py` |
| Copilot が作る HTML の工夫（[投稿](https://x.com/yuyanz_/status/2129484654029980084)・[記事](https://qiita.com/yuyanz/items/8072ab2500b0eef8d3d9)） | yuyanz | `research.md` |
| 報連相のメモ（[投稿](https://x.com/ysk_motoyama/status/1976611538544058845)・[記事](https://note.com/yusuke_motoyama/n/n6b0d5a36a93e)） | yusuke_motoyama | `research.md` |
| [Opus 5.6 の使い方](https://claude.dev/blog/getting-the-most-out-of-opus-5-6/) | Anthropic | `research.md` |
| [Claude Code の使い方の見直し](https://claude.dev/blog/rethinking-claude-code-best-practices/) | Anthropic | 各スキルの強い言い方の点検 |
| [考えずに承認しないチーム作り](https://speakerdeck.com/yuukiyo/building-teams-that-resist-cognitive-surrender-in-ai-dlc) | yuukiyo | `code-flow`（頼むメモ・予想・承認の画面） |
| [AI 4人で業務アプリを作り直した話](https://powerdaaps.hatenablog.com/entry/2026/07/26/204536) | powerdaaps | `code-flow`（失敗から検査を足す） |
| [レビュー支援の取り組み](https://tech.cygames.co.jp/archives/11637/) | Cygames | `code-flow`（呼び出し元と同じ処理も読む） |
| [動作確認を Chrome に任せる](https://x.com/dall_develop/status/2126183825147560225) | @dall_develop | `code-flow`（動かして確かめる） |
| [自分で良くなる AI の設計](https://zenn.dev/y8dectir/articles/61e0756987b143) | y8dectir | `presentation.md` |
