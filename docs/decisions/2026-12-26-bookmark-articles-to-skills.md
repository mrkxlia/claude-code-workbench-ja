# 2026-12-26 — ブックマーク記事の学びをスキルにする（infra-check の新設・pipeline の補強3点）

## 目的

記事は読んでも、使う場面で思い出せない。思い出さなくても効くように、作業の途中で発動するスキルに入れる。
対象はブックマークのうち、インフラ・開発・設計書づくりに関わる記事。本文を読めたものだけを採否の対象にし、
重要な事実は公式文書で確かめ直した（取得日はいずれも 2026-12-26。一部は検索側の保存版で、最も古いものは 2026-11-29）。

## 判断の基準

1. **記事を1本1スキルにしない。** 発火句が増えるほど、ほかのスキルの説明が一覧から落ちる
   （[description 予算](2026-10-03-skill-description-budget.md)）。同じ場面で効くものは1つにまとめる
2. **既存のスキルに置けるなら、そこへ足す**
3. **公式・著名 OSS に同じものがあれば作らない**（[教訓1](../lessons.md)）

## 取り込んだもの

### 1. infra-check（新設）

ネットワーク・DNS・セキュリティ・復旧・AD・監視の記事は、どれも「設計書や IaC を書くとき」に効く。既存のスキルには置き場所が無い。
`pipeline` に入れると AWS を使わない利用者の文脈も使うので、別プラグインにした。

**既存品との比較**（README ではなく SKILL.md と references の本文を読み、語で検索した）:

| 既存品 | 重なり | 無かったもの |
|---|---|---|
| [aws/agent-toolkit-for-aws](https://github.com/aws/agent-toolkit-for-aws)（AWS 公式・`aws-core` ほか） | Well-Architected の全項目評価、Route 53 の設定、エンドポイントの作成手順、Vault Lock の注意 | 使用中ドメインの Route 53 への移行順序、IaC で省略したときの TLS ポリシー、閉域 ECS に要るエンドポイントの組と S3 への送信許可。`aws-networking` は VPC・ロードバランサー・エンドポイントを対象外と明記している |
| [aws-samples/sample-claude-code-plugins-for-startups](https://github.com/aws-samples/sample-claude-code-plugins-for-startups)（`networking`・`security-review`） | CIDR の計画、エンドポイントの一覧、IAM と公開設定の点検 | 上と同じもの。検知が人に届くか、復元の試験 |

オンプレミスの AD はどちらも扱っていない。明確な利点は「公式の全項目評価を回すほどではない設計の途中で、
変えにくい・止まる・置いただけになる点だけを、日本語の設計書に対して出典つきで出す」こと。全項目評価は公式に譲る。

| 項目 | もとの記事 | 公式で確かめたこと |
|---|---|---|
| N1・N8 | [AWS VPC設計の基本と実践](https://note.com/ren_webstep/n/ne044ab966f7f)・[ECSのサービス間を繋ぐ6つの繋ぎ方](https://qiita.com/sh_fukatsu/items/524a76ad04930e774829) | CIDR は「変更できない」ではなく「大きさは変えられないが追加はできる」に直した |
| N2・N3 | [ECRとS3からのイメージプル仕組み](https://qiita.com/har1101/items/a6e5f0d2039bd0932511)・同上 | 必要なエンドポイントの組。マネージドインスタンスの分は記事だけ |
| N5・N6 | [外部接続リスク分類](https://qiita.com/Figure_Skate_IT/items/f917292498925c99fe8b) | N5 の経路制限。N6 は記事だけ |
| D1〜D6 | [なぜDNSは難しいと言われるのか？](https://x.com/tss_ontap_o/status/2016304836086784155) | 移行の順序と日数は公式文書が主 |
| S1・S2 | [ポスト量子暗号入門](https://speakerdeck.com/yama3133/ima-nusun-de-atode-toku-ni-sonaeru-aws-no-posuto-ryoushi-angou-nyuumon)・[耐量子暗号移行](https://speakerdeck.com/sato4mi/ima-kara-hajimeru-aws-kankyou-no-angou-ikou-posuto-ryoushi-jidai-ni-sonaeru) | コンソールと IaC で既定のポリシーが違うこと |
| S3・S4 | [AWSキー漏洩によるアカウント制限](https://speakerdeck.com/morizo_1984/aws-ni-tomerareru-kakugo-shi-temasu-ka) | GuardDuty の再通知の間隔。事例は一部脚色の断りがあるので、数字を根拠にしない |
| S5 | [ユーザーの権限でのOAuth連携](https://speakerdeck.com/hironobuiga/20261219-ai-builders-day-agentcore-gateway-oauth) | 記事だけ |
| R1〜R4 | [AWS Summit A107-1](https://pages.awscloud.com/rs/112-TZM-766/images/AWS-Summit-Japan-2026_A107_1.pdf) | Vault Lock の猶予と失敗条件、復旧データの安全確認 |
| A1〜A6 | [Active Directory の保護](https://speakerdeck.com/eurekaberry/active-directory-nobao-hu)・[閉域のオンプレADをGitHub Actionsで操作する](https://techblog.zozo.com/entry/new-employee-account-automation) | 態勢評価の項目と krbtgt の2回リセット |
| M1〜M3・Q1・Q2・I1 | [監視のベストプラクティス](https://ops-today.com/topics-174/)・[LINEヤフーAIOps](https://speakerdeck.com/lycorptech_jp/20260319a)・[要件定義のコツ](https://dev.classmethod.jp/articles/requirements-definition-tips-with-examples/)・[CDK社内ライブラリ](https://speakerdeck.com/gotok365/aws-summit-japan-2026) | ログの保存期間の既定だけ。ほかは記事だけ |

### 2. design-docs と design-doc-checker

- 基本設計書に「設計判断と理由」の章を足した。これまでの章立てには、なぜその構成か、何を採らなかったかを書く場所が無かった
- 要件の「現行踏襲」をやめ、中身を1つずつ挙げる。仮定で進めるものには決める期限と直す所を足す
- checker は、理由の欄が空いていないかだけを見る（良し悪しは見ない）

もと: [AIに設計を書かせるだけで、理解負債と実装漏れが激減した話](https://zenn.dev/peoplex_blog/articles/58d1235f59f88a)・
[要件定義のコツ](https://dev.classmethod.jp/articles/requirements-definition-tips-with-examples/)

### 3. gate-summary

要約に「いちばん効く判断」を1行足し、採らなかった案とそれを選んだほうがよい場合を並べた。要約が読みやすいほど吟味せずに承認しやすい。
自分の考えと比べる1点だけを残す。もと: [AI-DLC で認知的降伏に抗うチームづくり](https://speakerdeck.com/yuukiyo/building-teams-that-resist-cognitive-surrender-in-ai-dlc)

### 4. verify-fresh と fresh-verifier

指摘に「誰が・いつ・何に困るか」を足した。全件を出す決まりは変えず、直すものを人が選びやすくする。
もと: [仕様書に書けない品質をどう扱うか](https://share.google/CoYR0Bb0oyyIhXI5E)・
[AI開発で認知負荷を下げるささやかな工夫](https://zenn.dev/choimake/articles/ai-dev-cognitive-load-tips)

## 取り込まなかったもの

| 記事 | 理由 |
|---|---|
| [nihongo](https://github.com/AnIT012/nihongo)・[目が滑る文を直す](https://x.com/koder_dev/status/2132053667423605107) | 直した前後で数値や否定が変わったかまで検査する nihongo（MIT）があるので、README の「持たないもの」から案内する |
| [コードレビュー支援ツールの運用設計](https://tech.cygames.co.jp/archives/11637/)・[BUGMAP](https://developers.cyberagent.co.jp/blog/archives/63983/)・[AI4役の業務アプリ](https://powerdaaps.hatenablog.com/entry/2026/07/26/204536)・[暗黙知とLLM](https://dev.classmethod.jp/articles/why-tacit-knowledge-cannot-be-documented/) | 評価済み（[10-03](2026-10-03-tsundoku-claude-code-16-items-adoption.md)・[10-06](2026-10-06-tsundoku-agent-14-items-adoption.md)）。結論は変わらない |
| [DynamoDBのベクトル検索](https://zenn.dev/tosuri13/articles/567f25a4f3e9b5)・AgentCore と Bedrock の比較記事 | DynamoDB の注意は AWS 公式の `amazon-dynamodb` にもっと詳しくある。AgentCore は AWS 公式の `aws-agents` が扱い、変化も速い |
| [資料のストーリーライン](https://note.com/yusuke_motoyama/n/n512eaf54cbb9) | 読めたのは途中まで。スライドの構成はこのリポジトリの設計書スキルの範囲外 |
| Copilot の使い方、AI らしい HTML・スライドの直し方 | Claude Code の設計・レビューの場面で効かない。見た目は公式の `frontend-design` がある |
| 監視の記事にあるしきい値の数字 | 環境で変わる。AWS の推奨アラームと実績値から決めるよう書いた |
| 会員限定・画像だけで本文を読めなかった記事 | 中身を確かめられない |

## 確認できなかったこと

- 一覧の項目が実際の AWS・AD 環境で正しく当たるか（実環境では試していない）
- スキルが狙いどおりに発火するか。発火ケースは [`triggers.md`](../evals/triggers.md) に足したが、書いた環境で
  `claude plugin eval` を動かせず未実施
- N6・N7・N8・S3・S5・A6・M1・M3・Q1・Q2・I1 は記事だけが根拠
