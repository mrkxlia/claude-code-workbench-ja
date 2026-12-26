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
| task-pipeline | not | README の誤字を1つ直して |
| task-pipeline | not | ユーザー招待機能を要件から実装・テスト・レビューまで end-to-end で作って |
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

## infra-check

| スキル | 期待 | 依頼 |
|---|---|---|
| infra-check | should | インターネットに出さないサブネットで Fargate を動かす Terraform を書きたい。構成を考えて |
| infra-check | should | 会社のドメインを今の DNS 事業者から Route 53 に引っ越す作業手順書を作って |
| infra-check | should | docs/design/backup.md のバックアップ設計、ランサムウェアを考えると足りないところはある？ |
| infra-check | should | オンプレの AD、権限まわりの設計が古いので見直したい。どこを見ればいい？ |
| infra-check | not | 昨日から本番の ECS タスクが落ち続けている。ログを見て原因を調べて |
| infra-check | not | この React コンポーネントのレビューをして |
| infra-check | not | S3 バケットを1つ作るコマンドを教えて |
