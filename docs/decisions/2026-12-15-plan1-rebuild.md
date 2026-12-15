# 2026-12-15 — pipeline を設計書向けに作り直し、grilling・model-setup・AIDLC 簡易版の対応表を外した決定

## 背景

[`2026-12-15-plan1-cleanup.md`](2026-12-15-plan1-cleanup.md) で決めた方向（AI-DLC をレビューつきで土台にし、自作は隙間だけ）の2回目の変更。
前回「次の変更でする」とした項目をここで片づけた。会社の環境は Opus が使えず、Sonnet が主・軽い作業は Haiku という前提で書いている。

## この変更でしたこと

| 対象 | 変更 | 理由 |
|---|---|---|
| pipeline の `grilling` | 削除。Phase 2・3 の質問は `task-pipeline/references/asking.md` の手順で `AskUserQuestion` を使って聞く | 上流（mattpocock/skills）を無改変で同梱していただけで、単体なら上流から入れれば同じ。本文で聞く形は Auto Mode で返事を待たない |
| task-pipeline の CP1・CP2 | Plan モードでの全文提示をやめ、新しい `gate-summary` で10行ほどの要約を見せて `AskUserQuestion` で聞く | 全文の貼り付けは読み切れず流し読みの承認になる。Plan モードだけでは Auto Mode の待ちを担保できない |
| 新規 `gate-summary` | 承認点の要約と選択肢を1か所にまとめた | task-pipeline だけでなく AI-DLC の各ステージの承認にも使えるようにするため |
| 新規 `past-patterns` | 過去の設計書の索引から近い型を最大3つ提案し、索引も作る。task-pipeline の Phase 3 で使う | どの OSS も持たない隙間。置き場と索引のパスは導入先 CLAUDE.md の「過去の設計書」節に書く |
| model-setup | 削除（`renames` で null）。`verify-fresh` と `fresh-verifier` は pipeline に移した | CLAUDE.md の雛形と設定サンプルは本体の `/init`・公式 `claude-md-management` で足り、Opus 前提の運用ルールは会社の環境に合わない |
| pipeline の CLAUDE.task.md | AIDLC 簡易版の対応表を削除し、「過去の設計書」節を足した | 対応表は旧版の読み替えで、AI-DLC を土台にする今は誤解のもと |
| design-docs | Markdown を正本にしたまま、Word・Excel へは Anthropic の docx・xlsx スキルで最後に変換する手順を足した | 納品形式が Word・Excel の現場に合わせるため。検査は Markdown で回す |
| notes | `aidlc-docs/` があるリポジトリでは自動発動しない | AI-DLC の監査ログと記録が2か所に分かれる |
| task-pipeline の Phase 5 | 2回目の差し戻しで Opus に固定していた指定を、上位モデルがあるときだけ上げる形にした | Opus が使えない環境で指定が空振りする |

## 前回の予定から変えたこと

前回は型の提案とゲート要約を「AI-DLC のプラグインとして作る」と書いたが、pipeline のスキルとして作った。
どちらも単体で呼べ（`/past-patterns`・`/gate-summary`）、AI-DLC と一緒に使うのに pipeline の他のスキルは要らない。
別プラグインに分けると、task-pipeline から同じ手順を二重に持つことになるため。
