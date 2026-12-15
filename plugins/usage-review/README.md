# usage-review — トークン消費とセッション傾向の見直し

Claude Code と Codex CLI が手元に書くセッションログを読み、**どこにトークンを使っているか**と**どんな使い方の癖があるか**を
数字で出してから、根拠の強さ（論文・公式・コミュニティ比較・指針）つきの改善策を提案するスキルです。
集計から改善策の適用、効果の確かめまでをスキルが行い、**人に求めるのは採否の判断だけ**です（最後に1回まとめて聞きます）。
集計は同梱スクリプトで行うので、インストールやスラッシュコマンドの手入力は要りません。
金額や修正の自動適用が要るときだけ、本体の `/usage` や codeburn・optimAIzr 等を勧めます。

```
/usage-review            # 直近30日・両方を集計して改善策まで
/usage-review codex 7    # Codex だけ・直近7日
/usage-review tools      # 集計せず、合う道具を選ぶだけ
```

自然文でも発動します（「トークン使いすぎてる？」「Claude Code の使い方を見直したい」「使用量を見るツールはどれがいい？」）。

## なぜ必要か

使用量を見る道具は多く、目的（金額・上限のペース・無駄の削減・継続監視）と制約（インストール・送信・OS）で合うものが変わります。
このプラグインは同梱スクリプトで足りない目的（金額・自動適用・継続監視）のときだけ、**合う道具を選んで勧めます**。道具の比較は
[`references/tool-selection.md`](skills/usage-review/references/tool-selection.md) だけに書いています。

このスキル固有の役目は次の3つで、集計そのものではありません。

- **値を改善策に結ぶ** — どのシグナルにどの対策が効くかを、根拠の強さで格付けした表
  （[`references/improvement-catalog.md`](skills/usage-review/references/improvement-catalog.md)）で対応づける
- **Codex の設定への処方** — AGENTS.md・`config.toml` への差分案。Codex 本体も、比べた既存ツールも出さない
- **人の操作なしの集計** — 同梱スクリプトで両エージェントを並べ、キャッシュミスの原因まで出し、変更日の前後を比べる

## 収録物

| 種類 | 名前 | 中身 |
|---|---|---|
| スキル | `usage-review` | 目的と制約の確認 → 道具と経路の選定 → 集計（委譲か同梱スクリプト）→ 診断 → 改善策（各件に根拠の値・出典と強さ・効果の確かめ方） |
| スクリプト | `skills/usage-review/scripts/analyze_sessions.py`（中身は `usagelib/`） | 両方のログを読み取り専用・ネットワーク不使用で集計し JSON を出す（Python 3.9+・標準ライブラリのみ） |
| テスト | `tests/test_analyze_sessions.py` | 匿名のテスト用ログで数え方を固定する。CI で実行（配信はされるが動作には使わない） |

フックはありません（導入しても勝手には動きません）。

### 集計スクリプトが出すもの

- エージェント別: トークン（キャッシュなし入力・キャッシュ書込・キャッシュ読込・出力・reasoning）、キャッシュ読込率、
  キャッシュミス（Claude Code。離席後のミス・TTL・本体が記録した原因）、モデル別の出力、サブエージェントの割合、ツール呼び出しと失敗率（ツール別。利用者の拒否は別に数える）、圧縮回数、日別（UTC）
- セッション別（トークン上位）: 上の値に加えて、文脈のピーク、ユーザー発話数、繰り返し読んだファイル、繰り返したコマンド、シグナル
- ツールの使い方: その場で書いて実行したスクリプト（同じものの繰り返しはハッシュで）、専用ツールで済む読み取り・検索のシェル実行（Claude Code）、
  同時に呼べた候補の逐次呼び出し、失敗直後の同じ呼び出し、`Write` での丸ごと書き直し、毎セッションの準備コマンド
- 設定の手がかり: CLAUDE.md・AGENTS.md の行数とバイト数、設定済み MCP サーバー、Codex の `config.toml` のトークンに効くキーの値、
  接続先（Claude Code は Anthropic 直・Microsoft Foundry・Bedrock・Vertex、Codex は `model_provider` と Azure かどうか）
- 形式の健全性: ログを書いた CLI の版、Codex の未知の `type` の件数、usage の無い Claude の応答
- 前後比較（`--compare-at 変更日 --days N`）: 変更日の前後 N 日ずつの主な値と差

**書き込むもの**: 採用された改善策を適用した記録だけを `~/.claude/usage-review/applied.jsonl` に追記し、7日後の次回実行で効果を自動で前後比較します。
採用されなかったものは書きません。

**出さないもの**: プロンプト・応答・ツール出力の本文（件数とサイズだけ）、金額（単価は変わるので ccusage や `/usage`、Azure 等の接続先ならその請求に任せる）、
API キー・リソース名・デプロイ名などの接続設定の値（設定されているかだけ見る）。
コマンドは先頭80字だけ出し、トークン・パスワードらしい値は伏せ字にします（パターン照合なので完全ではありません）。

シグナルの閾値は `scripts/usagelib/rules.py` の定数で、経験則です（公式値ではありません）。

## 導入

### 方法1: プラグインで導入する

```
/plugin marketplace add mrkxlia/claude-code-workbench-ja
/plugin install usage-review@workbench-ja
```

### 方法2: コピーして導入する

```bash
mkdir -p ~/.claude/skills
cp -r plugins/usage-review/skills/usage-review ~/.claude/skills/
```

ログはユーザー単位なので、ユーザーのスキル（`~/.claude/skills/`）に置くのが向いています。
スクリプトだけを直接使うこともできます: `python3 plugins/usage-review/skills/usage-review/scripts/analyze_sessions.py --format text`

## 他プラグイン・本体機能との住み分け

| やりたいこと | 使うもの |
|---|---|
| Claude Code の金額・キャッシュミスと TTL・スキル/サブエージェント/プラグイン/MCP 別の内訳・推奨とその適用 | 本体の `/usage` |
| 使い方の摩擦（何に詰まったか）と CLAUDE.md の提案 | 本体の `/insights`（プロンプトの中身まで読む） |
| 金額の集計（日次・月次・両エージェント） | [ccusage](https://github.com/ccusage/ccusage) |
| **両エージェントの無駄を同じ物差しで見て、出典つきの改善策にする**・道具選び | **本プラグイン** |
| 堂々巡りをその場で止める | [unstuck](https://github.com/sniperunder123/unstuck) |
| 候補の道具を1つ深く評価する | [adoption-review](../adoption-review/) |

道具ごとの比較（対象・無駄の検出・導入・送信の有無）は [`skills/usage-review/references/tool-selection.md`](skills/usage-review/references/tool-selection.md) が正本です。

## 限界

- **ログの形式は公式に安定が保証されていない** — Claude Code の transcript も Codex の rollout も内部形式で、専業ツールでも
  形式の変化で何倍もずれる不具合が続いています。スクリプトは落ちずに読めた分だけ数え、読めなかったファイルと形式の変化の兆候を出します。
  公式に安定した形式か、codeburn が計画しているデコーダの切り出し（`@codeburn/core`）が出たら、Codex の読み取りはそちらに移す前提です
- **Codex の圧縮済みログ（`.jsonl.zst`）** は `zstd` コマンドか Python 3.14+ が無いと読めません。読めなかった件数は出力に出ます
- **古い形式の Codex ログ**（応答ごとの記録が無い版）は、fork・サブエージェントに再生された親の履歴を見分けられません
- **数え方が道具ごとに違う** — 絶対値は `/usage`・委譲先を正とし、このスクリプトは傾向と前後比較に使ってください
- **シグナルは判定ではない** — 大きなログを読む調査なら `large_tool_output` は妥当です。スキルは提案の前にそれを確かめます
- **ツールの使い方は形からの推定** — 逐次の読み取りが前の結果に依存していたか、その場のスクリプトが既存のツールで置き換えられたかは分かりません。
  利用者の言い直しは発話の本文を読まないと分からないので数えません

## ファイル構成

```
usage-review/
├── README.md
├── .claude-plugin/
│   └── plugin.json
├── skills/
│   └── usage-review/
│       ├── SKILL.md                          # /usage-review（手順の正本）
│       ├── scripts/
│       │   ├── analyze_sessions.py           # 集計の入口（引数と出力）
│       │   └── usagelib/
│       │       ├── claude.py・codex.py       # ログの読み取り（エージェントごと）→ 共通の形に直す
│       │       ├── model.py                  # 共通の形（Usage・ToolCall・Session）
│       │       ├── aggregate.py              # 数え方（トークン・キャッシュ・ツールの使い方）
│       │       ├── rules.py                  # 閾値とシグナルの規則
│       │       ├── report.py・config.py      # 出力の形・設定の手がかり
│       │       └── common.py
│       └── references/
│           ├── tool-selection.md             # 目的 × 制約 → 道具と経路（確認日つき・30日で引き直す）
│           └── improvement-catalog.md        # シグナル → 改善策（根拠の強さ A〜D つき）
└── tests/
    └── test_analyze_sessions.py              # 数え方のテスト（CI で実行）
```

## 出典

[MIT License](../../LICENSE)。独自実装です（既存ツールのコードは含みません）。

- 改善策: [Claude Code — Manage costs effectively](https://code.claude.com/docs/en/costs)、[Codex 設定リファレンス](https://developers.openai.com/codex/config-reference)
- Codex のログ形式: [openai/codex](https://github.com/openai/codex) の `codex-rs/history`・`codex-rs/protocol`（2026-12-10 取得）
- 比較した道具と調査の経緯: [`docs/decisions/2026-12-10-usage-review.md`](../../docs/decisions/2026-12-10-usage-review.md)
