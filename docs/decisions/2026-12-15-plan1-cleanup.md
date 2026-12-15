# 2026-12-15 — 方向を「AI-DLC をレビューつきで土台にし、自作は隙間だけ」に決め、最初の整理をした決定

## 背景

他の人気プラグイン・Skills と比べて差別化し、明らかに負けているものは削除も考える、という見直しをした。
調べた結果と判断表は別の文書にまとめ、方向は次の「案1改」に決めた（2026-12-15）。

- 土台は AI-DLC v2（awslabs/aidlc-workflows）。レビューとセンサーを有効にして使う
- 自作するのは、どの OSS も埋めていない2つだけ: **過去の設計書から型を提案する**ことと、**フェーズの関門の要約**
- 別モデルのレビューは Codex、Word・Excel の出力は Anthropic の docx・xlsx スキルに任せる
- Manual と Auto Mode の両方で動かす。本文で「STOP」と書いただけの承認点は、Auto Mode では人の返事を待たずに進みうる
- 会社の環境では Opus が使えない（Sonnet が主、軽い作業は Haiku）

## この変更でしたこと

| 対象 | 変更 | 理由 |
|---|---|---|
| agent-flow・unstuck・watch-kit | 削除（`renames` で null） | 上流を無改変で同梱していただけで、上流から直接入れれば同じ。README の「持たないもの」に上流へのリンクを残した |
| feedback-rules | Stop 検査がセッション前からの変更を数えないようにした | `changed_files.<session>.txt` を書くフックが無く、常に git の差分全体を検査していた |
| feedback-rules | PreToolUse の warn を Claude の文脈にも入れた | `systemMessage` は人間にしか見えず、warn が Claude に届いていなかった（[hooks](https://code.claude.com/docs/en/hooks)、2026-12-15 取得） |
| task-pipeline・pipeline-setup・pipeline-improve・review-panel | 承認を `AskUserQuestion` で聞くようにした | 本文だけの STOP は Auto Mode で素通りしうる |

## この変更でしなかったこと（次の変更でする）

- `grilling` の削除: pipeline の Phase 2・3、design-docs、manual 系、requirements-writer に深く組み込まれている。pipeline を設計書向けの軽いワークフローに作り直すときに一緒に外す
- model-setup の雛形と設定サンプルの削除、MODEL-GUIDE の Sonnet・Haiku 前提への書き換え、AIDLC 簡易版（v1）の対応表の削除: 参照が verify-fresh・evals・PROMPTS に広がっているため、作り直しと一緒にする
- 過去文書からの型提案とゲート要約のスキル: 作り直しの中で AI-DLC のプラグインとして作る

## 残したもの

`/codex-ask` は削除を検討したが残した。公式 `codex:codex-rescue` は相談と明示しないと書き込みモードで動くのが既定で、
`/codex-ask` は read-only の相談として渡す役目を持ち、`plan-review-codex.sh` もこれに誘導している。
