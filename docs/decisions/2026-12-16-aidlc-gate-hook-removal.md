# 2026-12-16 — AI-DLC の承認点に要約を促すフックを外し、AI-DLC のルールで足す形にした決定

## 背景

同日の PR #108 で、AI-DLC のステージ成果物が書かれたら gate-summary の形の要約を出すよう Claude に伝えるフックを
pipeline に足した（`hooks/hooks.json`・`aidlc_gate.py`・`aidlc-gate-hook.sh`）。マージ後に「本当に要るか」を
3つの立場（忙しい承認者・保守する側・運用とコスト）で敵対的に見直したところ、3つとも「外して作り直す」になった。

## 見直しで分かったこと

1. **AI-DLC v2 は各ステージの最後に要約を必ず出す** — `core/aidlc-common/protocols/stage-protocol.md` の
   「Completion Messages」Part 2「Summary (mandatory)」が、成果物の5〜10行の要約表を「ファイルを開かずに承認を決められるように」出すと定めている
   （awslabs/aidlc-workflows 717f2b7、2026-12-16 確認）。フックの前提（要約が出ないので流し読みで承認する）は v2 では成り立たず、
   要約が二重になって読む量が増える。Part 2 は「workflow instructions を書かない」とも定めており、gate-summary の「承認後にすること」とぶつかる
2. **AI-DLC 自身に、要約の中身を変える仕組みがある** — `aidlc/spaces/<space>/memory/project.md` のルールは毎ステージ読み込まれ、
   サブエージェントにも届く（AI-DLC ガイド 09 章）。数行の文章で済み、フォルダ構成の変更にも左右されない
3. **フックは壊れやすく、使わない人にも費用がかかる** — AI-DLC の置き場をコードで決め打ちしており、AI-DLC 側が変わると黙って効かなくなる。
   v1 の `aidlc-docs/` は v2 が自動で移行するので新しく使われない。pipeline を入れた全プロジェクトで、編集とプロンプトのたびに
   bash と Python を起動する（Linux で1回約40ms。会社の Windows ではもっとかかる見込み）
4. **lessons 教訓1（先に本体・公式・著名 OSS を確かめる）を飛ばしていた** — 作る前に AI-DLC の完了メッセージの仕様を読んでいれば作らなかった

## 決めたこと

1. フック一式（`hooks/hooks.json`・`aidlc_gate.py`・`aidlc-gate-hook.sh`・テスト）を外す。pipeline の `hooks/` は再び、導入先へコピーする資材だけになる
2. gate-summary は AI-DLC では使わないと書き、要約に「決めたこと・未解決の質問・置いた仮定」を足したい人向けに、
   `memory/project.md` に貼るルールの例を SKILL.md に置く
3. AI-DLC の簡単な使い方（`/aidlc express`・承認点の重みづけ・承認を減らす設定）を図にして `docs/aidlc/` に置く。
   承認点は AI-DLC が止まる場所なので消さないが、しっかり見る所とさっと通す所を分けて示す
4. 機能を外すので pipeline は 7.0.0 にする

## やらなかったこと

- フックを `if` で AI-DLC の置き場だけに絞る形。費用は下がるが、要約が二重になる問題は残る
- v1 だけにフックを残す形。v1 は新しく使われない
