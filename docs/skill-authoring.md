# skill-authoring — このリポジトリでスキルをどう書くか

公式ガイド **The Complete Guide to Building Skills for Claude** に沿ってスキルを書くための指針。
「**どのスキルを入れるか**」はルートの [`README.md`](../README.md) のプラグイン一覧を参照。
こちらは「**スキルをどう書くか**」（作者向け）。

## 出典

| 項目 | 値 |
|---|---|
| 資料 | The Complete Guide to Building Skills for Claude |
| URL | https://resources.anthropic.com/hubfs/The-Complete-Guide-to-Building-Skill-for-Claude.pdf |
| 取得日 | 2026-09-05 |
| 分量 | 33ページ・6章＋Reference A/B/C |

再取得と本文抽出:

```bash
curl -sSL -o guide.pdf "https://resources.anthropic.com/hubfs/The-Complete-Guide-to-Building-Skill-for-Claude.pdf"
python3 -c "
from pypdf import PdfReader
print('\n'.join((p.extract_text() or '') for p in PdfReader('guide.pdf').pages))" > guide.txt
```

このガイドは claude.ai のスキル配布を主な想定にしている。Claude Code 固有のフィールド
（`argument-hint`・`disable-model-invocation`・`hooks`）は登場しないが、**ガイドに無いこと自体は
違反ではない**。ガイドが明文で禁止している事項だけを制約として扱う。

## 3段階の開示（progressive disclosure）

| 段 | 中身 | いつ読まれるか | コスト |
|---|---|---|---|
| 1 | frontmatter（`name`・`description`） | **常時**。システムプロンプトに載る | 全スキル分が常に効く |
| 2 | SKILL.md 本文 | スキルが発動したとき | 発動時のみ |
| 3 | `references/`・`scripts/`・`assets/` | 本文から指示されたとき | 必要時のみ |

第1段が常駐するため、`description` の質がそのまま発動の質になる。逆に、長い手順を frontmatter に
書くのは最も高くつく。

**第1段には予算がある。** スキル一覧（全スキルの `name` + `description` の羅列）に割り当てられる
のは**モデルのコンテキストウィンドウの 1%**（`skillListingBudgetFraction` で変更可）。予算を
超えると説明文が短縮され、**呼び出し回数の少ないスキルから description が落ちる** —
公式は「Claude が要求と突き合わせるのに必要なキーワードごと削られうる」と書いている。
さらに**この一覧は圧縮後に再注入されない**（残るのは実際に起動したスキルの本文だけ）。

このリポジトリは8プラグイン・21スキルを配布するため、全部入れる利用者はこの予算に効く。
含意は2つ:

- **description は短いほうが強い。** 上限 1024 字は「そこまで書いてよい」ではなく「そこが壁」。
  現状の最長は `pipeline-setup` の 440 字
- **重要な使用例を先頭に置く。** 切り詰めは後ろから起きる
- 使わないプラグインは無効化する。何が使われているかは本体の `/skill-doctor` が出す

出典: [Extend Claude with skills](https://code.claude.com/docs/en/skills)（2026-09-07 取得）

## 圧縮後の再注入（第2段は「全部は」戻らない）

長いセッションでコンテキストが自動圧縮されると、**起動済みスキルの本文（第2段）は再注入されるが
上限がある** — 1スキルあたり 5,000 トークン、全スキル合計 25,000 トークンで、上限を超えると
**古く起動したものから脱落**する。切り詰めは**ファイルの先頭を残す**
（出典: [What survives compaction](https://code.claude.com/docs/en/context-window#what-survives-compaction)、
2026-09-06 取得）。

このリポジトリの執筆規約:

- **重要な指示・停止条件・禁止事項は SKILL.md の先頭寄りに置く。** 末尾に置いた規律は、
  長時間セッションの後半で切り落とされうる。`verify-fresh` の
  中核ルール、`adoption-review` の「中核ルール（これを守れないなら出力しない）」が
  いずれも本文の早い位置にあるのはこのため
- **「やらないこと」節を末尾に置く場合、そこにしか無い制約を作らない。** 末尾の禁止事項は
  リマインダとして書き、本体の手順側にも同じ制約を1行で織り込む
- 長い手順・表・テンプレートは `references/` に切る（下記「別冊に切る基準」）。
  第3段は必要時に読まれるので、圧縮の上限とは無関係に効く

なお CLAUDE.md・スコープ無しの `.claude/rules/`・auto memory・Plan モードの計画ファイルは
圧縮後に disk から再注入されるため、この上限の影響を受けない。**恒久ルールをスキル本文に
置かない**理由がもう1つここにある。

## フォルダ構成

```
your-skill-name/
├── SKILL.md        # 必須。ファイル名は完全一致（SKILL.MD・skill.md は不可）
├── scripts/        # 任意。実行可能なコード
├── references/     # 任意。条件付きで読ませるドキュメント
└── assets/         # 任意。テンプレート等
```

**スキルフォルダに `README.md` を置かない。** ドキュメントは SKILL.md か `references/` に置く
（リポジトリ全体の README は別。人間の読者向けなので必要）。

## frontmatter

### キーの採否（このリポジトリの方針）

| キー | 区分 | このリポジトリ | 理由 |
|---|---|---|---|
| `name` | ガイド必須 | **必須** | kebab-case・フォルダ名と一致・`claude`/`anthropic` を含まない（予約） |
| `description` | ガイド必須 | **必須** | 下記の型に従う |
| `argument-hint` | Claude Code 固有 | 使う | `/コマンド` の引数表示。**必ずクオートする**（後述） |
| `disable-model-invocation` | Claude Code 固有 | 使う | 明示起動専用にする（`pipeline-setup`・`pipeline-improve`） |
| `hooks` | Claude Code 固有 | 使ってよい | スキル起動中だけ有効なフック（現在使っているスキルは無い） |
| `compatibility` | ガイド任意 | 使ってよい | 外部バイナリ等の環境要件（1〜500字） |
| `license` | ガイド任意 | **使わない** | plugin.json とルート LICENSE が既に MIT を宣言済み。3つ目の写しになる |
| `metadata` | ガイド任意 | **使わない** | `metadata.version` は規約5（version は plugin.json のみ）と衝突する |
| `allowed-tools` | ガイド任意 | **使わない** | read-only 系スキルも `Bash`（`git diff` 等）と `Task` を要するため実質絞れない。read-only の担保はエージェント定義側（`tools:` と `--sandbox read-only` / `--trust-tools=read`）にある |

### 山括弧 `<` `>` は禁止

ガイドが **security restriction** として明記している（Field requirements と Reference B の2箇所）。
理由は frontmatter が Claude のシステムプロンプトにそのまま載るため、注入の面になりうること。

**プレースホルダは角括弧 `[]` を使う。**

```yaml
# 悪い例
argument-hint: "<対象>"
description: ... /verify-fresh <対象> での手動起動で発動する。

# 良い例
argument-hint: "[対象]"
description: ... /verify-fresh [対象] での手動起動で発動する。
```

入れ子になる場合は外側の角括弧を外す:
`"[uncommitted | base <branch> | <paths>]"` → `"uncommitted | base [branch] | [paths]"`

**本文（frontmatter 終端 `---` より下）は対象外。** 禁止の理由がシステムプロンプトへの混入である以上、
本文中の `<slug>` や出力テンプレートの `<ブリーフから再掲>` はそのままでよい。

### `argument-hint` はクオート必須

角括弧に変えるとき、クオートを忘れると YAML の解釈が変わる。実測:

| 書き方 | 解釈 |
|---|---|
| `argument-hint: [タスク内容]` | **list**（型が静かに変わる） |
| `argument-hint: [deep] [codex]` | **ParserError**（ファイルごと壊れる） |
| `argument-hint: "[対象]"` | str（正しい） |

### description の型

```
[何をするか] + [いつ使うか（トリガー句）] + [主要な能力] + [否定トリガー]
```

- **上限は 1024 字**（`when_to_use` を使う場合は両者の合計）。公式ガイド（PDF）と
  platform.claude.com の双方が明記する上限で、claude.ai へのアップロードと Skills API では
  **超過がハードエラー**になる。CI はこの 1024 字で判定する（以前は「日本語だから」という
  根拠で 1536 字にしていたが、1536 は Claude Code の**スキル一覧での切り詰め閾値**であって
  description の上限ではなかった）
- トリガー句は**ユーザーが実際に言う言葉**を「」で並べる（技術用語だけでは発動しない）
- 「〜は X に任せる」の否定トリガーを添える。これが無いと隣接スキルと衝突する
- **三人称で書く。** 公式が "Always write in third person. The description is injected into
  the system prompt, and inconsistent point-of-view can cause discovery problems" と明記して
  いる。「あなたが〜する」「〜してください」ではなく「〜するスキル」の形にする（CI が検査する）

## 本文の型

```
# スキル名 — 一行の要約
## 使い方 / 使いどころ・住み分け
## 前提            ← 外部バイナリ・認証が要るとき
## Common Issues   ← 外部プロセスを叩くとき（下記）
## フロー / ワークフロー
## やらないこと
## 連携
```

**具体的に書く。** 「検証する」ではなく、実行するコマンドと失敗時の見分け方を書く。

**Sonnet でも最後まで進むように書く。** 作りの甘いスキルでは、Sonnet は途中で確認のために止まり、
自律的に先へ進まない（下の出典の社内アンケート）。Opus では気にならない甘さが、Sonnet では止まる・
終わらないとして表に出る。次の4点を本文で満たす。

| 書くこと | 例 |
|---|---|
| **完了条件を先に決める** — 終わったと言える条件を、手を動かす前の段階で書かせる | task-pipeline の受け入れ基準と、その「確かめ方」 |
| **止まる場所を列挙し、それ以外では止まらないと書く** — 承認点は `AskUserQuestion` で聞き、列挙した場所以外のフェーズの切り替わりでは聞かない | task-pipeline「オーケストレーターのルール」の先頭、pipeline-improve の No-Stall |
| **判断は柔軟に、実行は確実に** — 迷う場面ごとの決め方を表にして、手順・コマンドは省略せずに書く | deliverable-builder「進め方」の表 |
| **機械で判定できることは hooks と CI へ** — 本文に「〜しないこと」と書くだけで済ませず、検査できるものはフック・CI・確かめ方のコマンドにする | pipeline の書き込みガード、このリポジトリの CI |

止まった・終わらなかった事例は LEARNINGS.md と `pipeline-improve` で拾い、スキルとルールに戻す。

出典: KINTO テクノロジーズ「[Sonnet で成果を出す設計と実践](https://speakerdeck.com/kintotechdev/sonnet-de-seika-o-dasu-sekkei-to-jissen)」
（スライド41〜44、2026-12-16 取得）。

**本文の長さ。** 公式は2つの数字を出しており、値が食い違う（どちらも公式）:

| 出典 | 目安 |
|---|---|
| platform.claude.com の best-practices・code.claude.com の skills | **500 行未満** |
| The Complete Guide to Building Skills for Claude（PDF・2026-01-26 版） | **5,000 words 未満** |

このリポジトリは CI で判定できる **500 行**を採る。超えたら `references/` に切る（下記の分冊基準）。

**references の置き方（公式の明文2件）:**

- **SKILL.md から1階層まで。** 分冊が分冊を参照する形にしない。公式は理由として
  「入れ子だと Claude が `head -100` のような部分読みで済ませ、情報が欠ける」ことを挙げている
  （以前この文書は入れ子を許していたが、公式の明文に合わせて改めた。CI が検査する）
- **100行を超える分冊には先頭に目次を置く。** 部分読みされても全体像が見えるようにするため

## Common Issues（エラー処理）

ガイドの "Include error handling" に対応する。書式は症状／原因／対処の3列表。

**付けるスキル**: 不透明に失敗しうる外部プロセスを持つもの（外部 CLI・`git`/`gh`・ネットワーク・
ファイル配置）。現状は codex-ask・kiro 系2・`pipeline-setup` の4つ。

**付けないスキル**: 会話で完結し、失敗モードが「要件が曖昧」「サブエージェントの出力が弱い」型のもの。
`## やらないこと`・`## 中核ルール`・`## 中断からの再開` が既に受けている。
無理に足すと水増しになり、ガイド自身が挙げる「冗長すぎて指示が守られない」失敗に転ぶ。

**書く視点**: 失敗の**検出**はサブエージェント定義側にあることが多い（`kiro-reviewer.md` の
「前段チェック」等）。スキル側は重複させず、**オーケストレーターの視点**で書く —
利用者に何が見え、このセッションが次に何をするか。

## 発動の調整

| 症状 | 対処 |
|---|---|
| 発動しない | トリガー句を増やす。ユーザーが実際に言う言葉か見直す。「Claude はこのスキルをいつ使う?」と聞くと description を引用して答えるので、足りないものが分かる |
| 発動しすぎる | ①否定トリガーを足す ②より具体的にする ③スコープを明示する |

**複数スキルが同じトリガー句を自称してはいけない。** どちらでもない依頼は、どちらも受けずに
本体機能（内蔵の Agent サブエージェント・`/code-review`）へ譲るのが正しい。

## 別冊（`references/`）に切る基準

**1回の実行で条件付きにしか読まないなら切る。順に全部読むなら切らない。**

| 例 | 判断 |
|---|---|
| `pipeline-setup` の `windows.md`（bash が無いときだけ）・`spec-summary.md`（フック配線時・不具合時） | **切る**。条件付き |
| `review-panel` の `personas.md`（Round 0 承認後）・`report-template.md`（deep のみ） | **切る**。条件付き |
| `task-pipeline` の各 Phase | **切らない**。Phase 0→5 で全節を順に読むので、切ると読み込み回数が増えるだけ |
| `pipeline-setup` の `deliverable-mode.md` | 毎回読むので本来は切らない側。本体に戻すと 500 行の目安を超えかけるため、例外として分冊のまま置いている |


## テスト

1. **発動テスト** — should / should NOT のクエリ表を作り、1シナリオ＝1セッションで確認する
2. **機能テスト** — 発動した後、書いたとおりに動くか
3. 記録は [`evals/`](evals/README.md) に置く（発火ケースは `triggers.md` → `claude plugin eval`、応答の中身は Markdown のシナリオで手動採点）

## CI が守っている項目

`.github/workflows/ci.yml` の「SKILL.md 検査」が機械化しているもの:

| 検査 | 内容 |
|---|---|
| frontmatter | 先頭にある・終端がある・YAML としてパースできる |
| `name` | 必須・kebab-case・ディレクトリ名と一致・予約語を含まない |
| `description` | 必須・`when_to_use` との合計で1024字以内 |
| description の人称 | 「あなた」「ください」等の一人称・二人称を含まないこと |
| キー集合 | 公式が受け付けるキー以外はエラー（打ち間違いが無言で無効化されるのを防ぐ） |
| 山括弧 | `name`・`description`・`when_to_use`・`argument-hint`・`compatibility`・`license`・`metadata` の値に `< >` があればエラー |
| `argument-hint` | 文字列であること（クオート漏れの検出） |
| 本文 | 500行以内 |
| レイアウト | スキル直下は `SKILL.md` のみ／`references/*.md` が **SKILL.md から直接**到達できる（1階層） |
| 分冊の目次 | 100行超の `references/*.md` は先頭20行に「## 目次」を持つ |
| agent の description 合計 | 全サブエージェント合計 12,000 字以内（公式は 15,000 トークン超で起動時警告。日本語は1字≒1トークンとみなす） |
| 自動発火スキルの description 合計 | `disable-model-invocation` でない `plugins/*/skills/*` の `description`＋`when_to_use` が合計 7,500 字以内。スキル一覧の予算（文脈の1%・全プラグイン共有）を超えると description が落とされるため。実測と経緯は [`decisions/2026-10-03-skill-description-budget.md`](decisions/2026-10-03-skill-description-budget.md) |

**キー集合は固定しない。** 公式が受け付けるキーは増える。集合を固定した検査は、やがて
正しい機能を禁止する側に回る（[`lessons.md`](lessons.md) 教訓9）。公式ドキュメントを見て
追随させること。

## サブエージェント（`agents/*.md`）の規約

出典: [Create custom subagents](https://code.claude.com/docs/en/sub-agents)（2026-09-07 取得）

- 必須は `name` と `description` のみ。このリポジトリは可読性のため `tools`・`model`・`color` も必須にしている
- **`description` の合計に予算がある。** 組み込み以外の合計が 15,000 トークンを超えると起動時に警告が出る。
  現在31体で 7,001 字。CI が 12,000 字で止める
- **`tools` と `disallowedTools` を両方書いた場合、`disallowedTools` が先に適用される**
- 自発的な委譲を促したいときは description に「積極的に使う」相当の語を入れる
  （公式は "use proactively" を挙げている）
- **プラグイン配布のサブエージェントでは `permissionMode` / `mcpServers` / `hooks` は無視される**
- 非 fork のサブエージェントは会話履歴・過去のツール結果・output style・**メイン会話の auto memory** を
  引き継がない。一方で **CLAUDE.md 階層は全部読む**。委譲プロンプトに書かないことは伝わらない
- 同時実行の上限は既定20体（`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`）、spawn の入れ子は深さ3
- ツール名は現在 **`Agent`**（`Task` は v2.1.63 以降エイリアス）

**機械化していない**（人がレビューする）: description が「何を＋いつ」を含むか、トリガー句が
実際の言い回しか、否定トリガーが足りているか、Common Issues の内容が実際の失敗モードと合っているか。

---

## 2026-09-05 監査の結果

全20スキルを上記の基準で照合した。**変更しなかったものも全件挙げる**。

> 監査後に追加した `design-docs`（pipeline 2.3.0）・`deep-understand`（learning-coach 0.1.0）は、
> この監査基準に沿って新規作成した（山括弧なし・`argument-hint` クオート済み。`design-docs` は
> 条件付き分冊2本、`deep-understand` は全節を順に読むため分冊なし）。
> 監査表そのものは記録として当時のまま残す。

### (b) 違反 — 修正した

| 対象 | 分類 | 重大度 | 所見 | 対応 |
|---|---|---|---|---|
| 13スキル | frontmatter | **高** | `description`・`argument-hint` に `< >`。ガイドが security restriction として2箇所で禁止 | 角括弧に統一 |
| `build-with-tests`・`clarify`・`feature-pipeline`・`task-pipeline` | frontmatter | 中 | `argument-hint` がクオート無し。角括弧化すると list 化・パースエラーになる | クオート追加 |
| `review-panel` | レイアウト | 中 | `personas.md`・`report-template.md` がスキル直下 | `references/` へ移動。参照3箇所を Markdown リンク化 |
| `codex-ask` / `kiro-ask` | 発動 | 中 | 「セカンドオピニオン」「別の AI の意見も」を両方が自称 | 両方から削除。内蔵 Agent サブエージェントへ譲る |
| `codex-review` / `kiro-review` | 発動 | 中 | 「セカンドレビュー」「別の AI にレビューさせて」を両方が自称 | 両方から削除。`/code-review` へ譲る |
| codex系4・kiro系2・`pr-merge`・`pipeline-setup` | エラー処理 | 中 | 外部プロセスを叩くのに失敗モードの記載が無い | `## Common Issues` を追加 |

### (a) 準拠済み — 変更なし

| 対象 | 所見 |
|---|---|
| 全20スキルの `name` | kebab-case・ディレクトリ名と一致・予約語なし |
| 全20スキルの `description` 字数 | 全件 1024 字以内（ガイド上限） |
| 全20スキルの `SKILL.md` 命名 | 完全一致 |
| 全20スキルの description 構造 | 「何を＋いつ＋トリガー句」を既に満たす。日本語の「」トリガー句は良い実践 |
| スキル直下の `README.md` | 元から1件も無い |
| `pipeline-setup` の `references/` 分冊 | 条件付きで読む windows.md・spec-summary.md と、500 行の目安のために切った deliverable-mode.md（2026-10-06 にコードモードを削除して片方読みでなくなった） |
| `task-pipeline`・`notes` | 分冊しない判断を維持（全節を順に読むため。上記「別冊に切る基準」） |
| 残り12スキルの Common Issues | 会話で完結し外部依存が無いため付けない（水増し回避） |
| `review-panel` の外部依存 | codex/kiro パネリストは opt-in で欠席縮退する設計。`compatibility` は付けない |

### 積み残し

- **`compatibility` の付与** — 今回は付けていない。外部 CLI が要る7スキルの「前提」節は本文（第2段）に
  あり、発動前には読まれない。frontmatter に上げるかは、過剰発動とのトレードオフを実測してから決める
