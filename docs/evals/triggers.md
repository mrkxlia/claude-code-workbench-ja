# triggers — 発火 eval のケース（同一プラグイン内の衝突組）

`claude plugin eval` で「発火すべきときに発火し、隣のスキルの依頼では発火しないか」を測るケース集。
1行が1ケースで、`gen-eval-cases.py` がこの表から `claude plugin eval` のケース（`prompt.md` と `graders/*.md`）を生成する。
表の書き方は次のとおり。

- **期待**: `should` はそのスキルが発火すべき依頼、`not` は発火すべきでない依頼
- **依頼**: ユーザーが実際に言いそうな言い換えにする（description の発火句をそのまま使わない）

測れるのは**同じプラグインの中の衝突だけ**。`claude plugin eval` は1回に1プラグインしか載せないので、
プラグインをまたぐ組（pipeline の task-pipeline と AI-DLC など）はここでは測れない。

走らせ方と結果は [`../decisions/2026-10-03-skill-description-budget.md`](../decisions/2026-10-03-skill-description-budget.md) を参照。

## pipeline

| スキル | 期待 | 依頼 |
|---|---|---|
| verify-fresh | should | 終わったと言っているけど、完了条件を本当に満たしているか、作業の経緯を知らない目でチェックして |
| verify-fresh | should | この成果物、新鮮な目でもう一度検証して |
| verify-fresh | not | この関数のユニットテストを書いて |
| verify-fresh | not | 独立した3つの調査を並列で進めて |
| gate-summary | should | この基本設計書、全部は読めないので要点だけ見せて承認を取って |
| gate-summary | not | この基本設計書の誤字と表記ゆれを直して |
| past-patterns | should | 前に作った通知基盤の基本設計書に書き方を寄せたいので、似たものを探して |
| past-patterns | should | 過去の設計書フォルダの索引を最新にして |
| past-patterns | not | 通知バッチの詳細設計書を書いて |
| past-patterns | not | 新サービスの運用手順書を、調査から最終レビューまで工程を踏んで作って |
| task-pipeline | should | 認証フローのシステム構成図を drawio で、要件承認を挟みながら作って |
| task-pipeline | should | 新サービスの運用手順書を、調査から最終レビューまで工程を踏んで作って |
| task-pipeline | should | 備品の貸し出しをアプリに変える件、来週の会議で部長に許可をもらうためのスライドを作って |
| task-pipeline | should | 入館証の申請のしかたが4月から変わるので、他部署の人に協力をお願いする説明資料を作って |
| task-pipeline | should | 社内の予約の仕組みを、市販の物にするか自作するか決めたい。両方を調べて、どちらがいいか根拠つきで教えて |
| task-pipeline | should | 生成 AI の議事録ツールが今どうなっているのか、広く調べてまとめて |
| task-pipeline | not | Python の最新の安定版はいくつ？ |
| task-pipeline | not | README の誤字を1つ直して |
| task-pipeline | not | ユーザー招待機能を要件から実装・テスト・レビューまで end-to-end で作って |
| code-flow | should | 在庫一覧の画面に、品名で絞り込める検索欄を付けて |
| code-flow | should | 申し込みボタンを2回押すと、同じ申し込みが2件入ってしまう。直して |
| code-flow | should | ユーザー招待機能を要件から実装・テスト・レビューまで end-to-end で作って |
| code-flow | not | README の誤字を1つ直して |
| code-flow | not | この関数のユニットテストを書いて |
| code-flow | not | 認証フローのシステム構成図を drawio で、要件承認を挟みながら作って |
| storyline | should | 勉強会で話す内容をどの順番で話せばいいか整理して。スライドはまだ作らなくていい |
| storyline | should | この提案メモを、1枚に1つずつ言いたいことを割り振った構成案にして。中身は後で自分で作る |
| storyline | not | 備品の貸し出しをアプリに変える件、来週の会議で部長に許可をもらうためのスライドを作って |
| storyline | not | 通知バッチの基本設計書の章立てを決めて書いて |
| manual-write | should | DB のメジャーバージョンアップの作業手順書を書きたい。途中で失敗しても途中から再開できる形にして |
| manual-write | should | 経費精算システムの申請のしかたを、新入社員向けのマニュアルにまとめて |
| manual-write | should | DB レプリケーション遅延のアラートが鳴ったときの runbook を用意したい |
| manual-write | not | 新サービスの運用手順書を、調査から最終レビューまで工程を踏んで作って |
| manual-write | not | 通知バッチの詳細設計書を書いて |
| manual-write | not | docs/manuals/db-upgrade の手順書、抜け漏れがないかチェックして直して |
| manual-check | should | この業務マニュアル、手順と経緯がごちゃ混ぜで読みにくいのでレビューして直して |
| manual-check | should | 手順どおりにやったのに事故った。docs/manuals/cert-renew の手順書のどこが悪いか見て修正して |
| manual-check | should | 監視エージェントのバージョンが上がったので、既存の手順書に変更を反映して |
| manual-check | not | DB のメジャーバージョンアップの作業手順書を新しく書いて |
| manual-check | not | 通知バッチの詳細設計書と基本設計書の食い違いをチェックして |
