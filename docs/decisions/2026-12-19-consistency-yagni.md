# 2026-12-19 — 全体の整合チェックと YAGNI での削除

PR #109〜#111 のマージ後に、リポジトリ全体を規約（特に規約7「1つの事実は1か所」・規約8「経緯を利用者向け文書に書かない」）と
`docs/README.md` の「残す基準」で見直した。

## 削ったもの

| 対象 | 理由 |
|---|---|
| `decisions/2026-09-03-fable-5-1-audit.md` | 対象の model-setup は削除済みで、現行のコードの理由になっていない（残す基準） |
| `skill-authoring.md` の「2026-09-05 監査の結果」 | 削除済みのスキル（clarify・codex-review 等）を並べた当時の表。書き方の手引きに経緯は要らない（規約8）。`git show` で引ける |
| cli-bridge README の「旧 codex-bridge / kiro-bridge を入れていた場合」と廃止の経緯へのリンク | 3か月前の移行案内。改名はマーケットプレイスの `renames` が引き継ぐ（規約8） |
| plugin.json の description に書いた「スキルN種・エージェントN種」 | README と二重に持つ数（規約7）。規約5 が実例に挙げたずれの原因そのもの |
| CLAUDE.md のプラグイン名と数の写し | marketplace.json とルート README の写し（規約7） |
| evals の「AI-DLC の承認で gate-summary が発火すべき」ケース | #111 で gate-summary は AI-DLC では使わないことにした |

## 直したもの

- ルート README が存在しない「おすすめ Skills ガイド」を docs/ の中身に挙げていた
- pipeline README のエージェント表に `fresh-verifier` が無かった
- `lessons.md` 教訓4 が規約1 の古い書き方を引いていた
- notes スキルが AI-DLC v1 の `aidlc-docs/` しか見ていなかった。v2 の `aidlc/` も見る（v2 は判断と経緯を
  `aidlc/spaces/<space>/intents/<記録>/audit/` に残す。awslabs/aidlc-workflows の docs/guide/10-state-and-audit.md、2026-12-19 確認）
- feedback-rules の Stop フックがループを打ち切るときの知らせを stderr に書いていたため、#110 でシムが stderr を捨てるようになってから
  誰にも見えなくなっていた。`systemMessage` で返す
- pickup README にマーケットプレイスからの導入手順が無かった（`claude plugin validate` の助言）

## 残したもの

- 積読索引の照合に使う記録、現行のプラグインの理由になっている記録（cli-bridge 統合・grilling の未回答の扱い等）
- marketplace.json の `renames`（旧名で入れている人に削除・改名を知らせる公式の仕組み）
