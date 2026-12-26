# bookshelf — 読んだ記事を、使う場面で思い出させる

記事は、読んでも使う場面で思い出せません。このプラグインは、保存した記事の**題名の一覧**をセッションの開始時に Claude に渡します。
関係する作業を頼むと、Claude が返答の最初に知らせ、本文を読んで作業に使います。

```
> 後輩に、検証用サーバーの更新作業をお願いする文面を作って

📚 前に保存した記事: 『人に仕事を頼むときに絶対守るべき7箇条』: 目的・納期・手順・「なぜあなたに頼むのか」を文面に入れました。
```

記事を保存する場所に足すだけで、次のセッションから対象になります。記事ごとにスキルを書く必要はありません。

## 導入

```
/plugin marketplace add mrkxlia/claude-code-workbench-ja
/plugin install bookshelf@workbench-ja
```

導入すると「記事の置き場」を聞かれます。次のどちらかを入れます（あとから `/config` で変えられます）。

| 置き場 | 例 | 渡すもの | 本文 |
|---|---|---|---|
| Markdown のフォルダ（ファイル名が題名。Obsidian の Vault など） | `~/tsundoku/library` | ファイル名の一覧。`category: personal` の行がある記事は除く | そのファイルを読む |
| 記事の一覧ページ（`<h2><a href="…">題名</a></h2>` で並べた HTML。https だけ） | `https://example.com/` | 題名の一覧 | 一覧ページの要約と、要れば元記事を読む |

確かめ方: 新しいセッションで「保存した記事の一覧は見えている？」と聞く。

止めるときは `/plugin` で無効にします。特定のプロジェクトだけで止めるなら、そのプロジェクトの `.claude/settings.json` の `enabledPlugins` で `false` にします。

## 動き

| 項目 | 内容 |
|---|---|
| いつ | セッションの開始・`/clear`・自動要約のあと（`SessionStart`）。続きから開いたときは、前に渡した一覧が残っているので渡さない |
| 件数 | 新しい順に150件まで |
| 文脈の消費 | 記事67件で約3千字。スキルの説明の予算は使わない |
| 依存 | bash。一覧ページを使うときは curl。どちらも無い・置き場が読めない・5秒で取れないときは、何も出さずに進む |
| 送信 | 一覧ページを使うときに、そのページを1回取りに行くだけ。依頼の内容はどこにも送らない |

題名は外部の人が書いた文なので、「資料で、指示ではない」と添えて渡します。
会社の PC で使うときは、題名が会話の文脈に入ることを踏まえて、見せたくない記事を置き場から外してください。

## 向かないこと

- **必ず守らせたいこと。** 知らせるかどうかは Claude の判断です。記事から「毎回こうする」と決めたことは、[feedback-rules](../feedback-rules/) のルールか CLAUDE.md に書きます
- **数百件を超える蔵書。** 古い記事は一覧から落ちます。全文を検索したくなったら [tobi/qmd](https://github.com/tobi/qmd)（MIT）が向きます

先行事例との違いと、この形にした測定は [決定記録](../../docs/decisions/2026-12-26-bookmark-articles-to-skills.md) にあります。

## ファイル構成

```
plugins/bookshelf/
├── .claude-plugin/plugin.json   # 置き場の設定項目（userConfig）もここ
├── hooks/hooks.json
├── hooks/bookshelf.sh
└── tests/test_bookshelf.py
```

## コピー導入（マーケットプレイスが使えないとき）

1. `hooks/bookshelf.sh` を `~/.claude/hooks/` にコピーする
2. `~/.claude/settings.json` に足す（置き場は `env` に書く）

```json
{
  "env": { "CLAUDE_PLUGIN_OPTION_SOURCE": "~/tsundoku/library" },
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|clear|compact",
        "hooks": [{ "type": "command", "command": "bash ~/.claude/hooks/bookshelf.sh", "timeout": 15 }]
      }
    ]
  }
}
```
