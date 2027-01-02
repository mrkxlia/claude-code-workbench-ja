# AI-DLC のいちばん簡単な使い方

コードの機能開発は [AI-DLC](https://github.com/awslabs/aidlc-workflows)（v2）に任せます（このリポジトリは同等品を持たない）。
AI-DLC は大きな機能向けに30ステージありますが、最初は `express`（7ステージ）で「質問に答える → 要約を見て承認する」の繰り返しだけ覚えれば足ります。

![AI-DLC のいちばん簡単な使い方](how-to-use.svg)

## 要点

- **始め方** — プロジェクトで最初に1回 `aidlc config --harness claude` と `aidlc doctor`。あとは Claude Code で `/aidlc express <作りたいもの>`。
  小さな修正は `bugfix`、試作は `poc`、本番の大きな機能だけ `feature`。`express` はレビュー役を使わないので、
  **終わったら必ず `/code-review` を通す**。データの形・権限など、あとから戻しにくい変更は `classic` にして、設計も読む。
  前後（頼むメモ・動作確認とレビュー・結果）も含めて任せるなら、pipeline の [`/code-flow`](../../plugins/pipeline/README.md#コードの変更) を使う
- **承認点は消せないが、重みは変えてよい** — AI-DLC は初期化以外の各ステージで止まり、5〜10行の要約表と Approve / Request Changes を出す。
  しっかり読むのは「何を作るか」が決まる要件分析。ほかは要約表を見て、気になる所がなければ承認でよい
- **返事は普通の言葉でよい** — 「OK、ただし〜を直して」は承認と修正の両方として扱われる
- **質問と確認を減らす** — 小さいスコープを選ぶ。「以降はおすすめの回答で」と言えば質問を任せられる（承認は残る）。
  `feature` の実装中は「Continue automatically」で途中の確認を省ける
- **要約に足りない項目があるとき** — `aidlc/spaces/<space>/memory/project.md` に数行足す。例は pipeline の
  [gate-summary](../../plugins/pipeline/skills/gate-summary/SKILL.md#ai-dlc-では重ねない)

## もっと知りたいとき

- 公式の [Onboarding: A Guided First Week](https://awslabs.github.io/aidlc-workflows/guide/onboarding/)（英語）— `express` の試走から順に5回走らせる手引き。この図の元
- 公式の [Getting Started](https://awslabs.github.io/aidlc-workflows/guide/01-getting-started/)（英語）— 導入手順
- AWS Japan の [AI-DLC Workflows 2.0 とは何か、そしてどう実装されているか](https://zenn.dev/aws_japan/articles/aidlc-workflows-v2-harness-engineering)（日本語、2.11.1 時点）— 使い方の入門ではなく仕組みの解説

出典: awslabs/aidlc-workflows の `docs/guide/onboarding.md`・`04-phases-and-stages.md`・`05-scopes-and-depth.md`・`07-interaction-modes.md`・
`core/aidlc-common/protocols/stage-protocol.md`（2026-12-16、v2.12.0 時点の main 717f2b7 で確認）。
