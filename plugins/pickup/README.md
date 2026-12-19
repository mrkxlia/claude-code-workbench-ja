# pickup — 中断した作業に5分で戻る3行メモ

いちばん重いのは、作業そのものより**戻るとき**です。「どこまでやったっけ」「何から始めるんだっけ」を思い出すのに時間がかかり、
そのまま別のことを始めてしまう。案件を並行で抱えているほど、それが増えます。

このプラグインは、プロジェクトごとに3行だけの再開メモを残し、次にそのフォルダで Claude Code を開いたときに**最初に出します**。

```
📌 前回（2日前）: 保存ボタンだけ未実装
▶ 次の一歩: src/save.ts を開いて onSave を書く
ほかに止まっている作業 3 件（/pickup:pickup all）
```

覚えておくことは何もありません。作業が進んだのにメモが古いままなら、20分おきに Claude が自分で書き直します。

| 項目 | 内容 |
|---|---|
| メモ | `.claude/pickup.md`（いまどこ・次の一歩・詰まりの3行。git 管理下なら `.git/info/exclude` に足すのでコミットに混ざらない） |
| 一覧 | `~/.claude/pickup/index.json`（`CLAUDE_CONFIG_DIR` があればその下）。全プロジェクトの最新メモ |
| 依存 | Python 3（標準ライブラリのみ）と git。どちらも無い・Python が動かない（Windows のストア版の呼び出し口など）ときは黙って何もしない |
| 送信 | しない。読み書きするのは上の2か所とセッションごとの小さな状態ファイルだけ |

## 使い方

| いつ | どうする |
|---|---|
| 開いたとき | 何もしない。前回のメモがあれば最初に出る。続きを頼めば次の一歩から始まる。別件を頼めばメモには触れない |
| 作業中 | 何もしない。ファイルが変わったのにメモが20分以上古いと、Claude が返答の終わりにメモを書き直す |
| やめるとき | `/pickup:pause`（「今日はここまで」でも発動）。3行を書いて見せて終わる |
| どれをやるか迷ったとき | `/pickup:pickup all`。止まっている作業を新しい順に並べ、今やる1つを勧める |
| やめた作業を一覧から外す | `/pickup:pickup forget パス` |

### メモの形

```markdown
# 再開メモ
- いまどこ: 保存ボタンだけ未実装
- 次の一歩: src/save.ts を開いて onSave を書く
- 詰まり: なし
```

次の一歩は「5分でできる1手」に限ります（動詞で始め、ファイル名かコマンドを入れる）。大きな仕事は最初の5分だけを書きます。
手で書き直しても構いません。3行の頭（`いまどこ`・`次の一歩`・`詰まり`）が残っていれば読めます。

## 設定

| 環境変数 | 既定 | 意味 |
|---|---|---|
| `PICKUP_NUDGE_MINUTES` | `20` | 書き直しを促す間隔（分）。`0` で促さない（開いたときに出すのは続く） |

## フック

| イベント | 役割 |
|---|---|
| `SessionStart` | メモを人に1〜3行で見せ（`systemMessage`）、Claude には文脈として渡す（`additionalContext`）。圧縮のときは出し直さない |
| `Stop` | メモ以外の変更があり、前回メモを書いて（または促して）から `PICKUP_NUDGE_MINUTES` 分たっていれば、1回だけ書き直させる（`decision: block`） |

変更の判定は `git diff HEAD` と未追跡ファイルの一覧の指紋で行います。git 管理外のフォルダでは促しません（開いたときに出すのは動きます）。

## 先行事例との線引き

引き継ぎメモの OSS は多くあります。**次の担当者（人・AI）へ詳しく渡したいなら、それらのほうが向いています。**

| 先行事例 | 違い |
|---|---|
| [apurvbazari/claude-plugins の handoff](https://apurvbazari.github.io/claude-plugins/handoff/) | 自分で `/handoff:pickup` を打つまで何も出ない（2.0 で開始時の通知を外した）。メモは詳しい（読む順・やらないこと等） |
| [obie/auto-handoff](https://github.com/obie/auto-handoff) | 50分放置で自動保存。次の Claude セッション向けの詳しい文書で、複数プロジェクトの一覧は無い |
| 本体のセッション名・`/resume` | 会話を丸ごと戻す。戻る前に「何をすべきか」は出ない |

pickup は**自分が戻るため**だけの道具で、①開いた瞬間に3行が出る、②次の一歩を5分の1手に限る、③全プロジェクトの止まっている作業を1か所で見る、の3点に絞っています。

## 導入

```
/plugin marketplace add mrkxlia/claude-code-workbench-ja
/plugin install pickup@workbench-ja
```

## コピー導入（マーケットプレイスが使えないとき）

1. `plugins/pickup/hooks/` を `~/.claude/pickup-plugin/hooks/` などにコピーする
2. `plugins/pickup/skills/pause` と `skills/pickup` を `~/.claude/skills/` にコピーする（コマンドは `/pause`・`/pickup` になる）。
   `skills/pickup/SKILL.md` の `${CLAUDE_PLUGIN_ROOT}` はコピー先の絶対パスに書き換える
3. `~/.claude/settings.json` の `hooks` に、`hooks/hooks.json` と同じ2つ（`SessionStart`・`Stop`）を足す。`${CLAUDE_PLUGIN_ROOT}` はコピー先の絶対パスに置き換える
