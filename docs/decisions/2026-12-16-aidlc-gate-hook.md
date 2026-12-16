# 2026-12-16 — AI-DLC の承認点で gate-summary を自動で使わせるフックを足した決定

## 背景

[`2026-12-15-plan1-rebuild.md`](2026-12-15-plan1-rebuild.md) で承認点の要約 `gate-summary` を作ったが、AI-DLC で進めるときは
毎回 `/gate-summary` を打たないと使われない。打ち忘れると長い成果物を流し読みで承認しがちになる。
[`2026-12-16-pickup.md`](2026-12-16-pickup.md) のとおり、使われ続けるのは導入するだけで動くものなので、フックで促す。

## 決めたこと

1. **フックは承認を聞かない。文脈を足すだけ** — `PostToolUse` の `additionalContext` で「承認を聞くときは要約を出し、全文を貼らない」と伝える。
   承認そのものは AI-DLC のゲート（v2 は `AskUserQuestion`）に任せる。フック側で承認を求めると AI-DLC のゲートと質問が二重になり、
   Auto Mode で確実に待つのは `AskUserQuestion` のほうである
2. **質問は1回だけ** — AI-DLC v2 は自分のゲートを `AskUserQuestion` で出すので、gate-summary の選択肢は重ねない。聞かない版（v1）だけ gate-summary の選択肢で聞く
3. **対象は v2 と v1 の両方の置き場** — v2 は `aidlc/spaces/<space>/intents/<記録>/`（AI-DLC の Artifacts Reference、2026-12-16 確認）、
   v1 は `aidlc-docs/`。状態・監査ログ・質問ファイル・日記・初期化ステージ（ゲートが無い）は除く
4. **促しすぎない** — 同じステージのフォルダにつき、ユーザーが返事をする（`UserPromptSubmit`、または `AskUserQuestion` への回答）まで1回だけ。
   差し戻し後の作り直しでは返事を挟むので、また伝わる
5. **置き場は pipeline の `hooks/hooks.json`** — gate-summary が pipeline にあり、別プラグインに分けると片方だけ入れた状態で動かない。
   pipeline の他のフックは導入先へコピーする資材のまま（`hooks.json` に載せない）
6. **command フック＋標準ライブラリの Python**（pickup と同じ）。PowerShell 版は持たない。Windows は Git Bash で動き、Python が無い・動かなければ黙って何もしない。bash が無い環境では起動に失敗する（README に明記）

## やらなかったこと

- `Stop` で最後の返答を見て承認の聞き方を直させる形。返答の判定が不確かで、承認の質問を出したあとに割り込むことになる
- 無効化の環境変数。いま止めたい場面が無い（必要になったら足す）
