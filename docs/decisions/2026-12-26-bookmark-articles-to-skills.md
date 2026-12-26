# 2026-12-26 — ブックマーク記事の学びをスキルにする（OSS に任せるものと、infra-check・pipeline で持つもの）

## 目的

記事は読んでも、使う場面で思い出せない。思い出さなくても効くように、作業の途中で発動するスキルに入れる。
対象はブックマークのうち、インフラ・開発・設計書づくりに関わる記事。本文を読めたものだけを採否の対象にし、
重要な事実は公式文書で確かめ直した（取得日はいずれも 2026-12-26。一部は検索側の保存版で、最も古いものは 2026-11-29）。

## 判断の基準

1. **もっと良い OSS のスキルがあれば、それを使う。** 自作するのは、本文を読み比べて無かった点だけにする（[教訓1](../lessons.md)）
2. **記事を1本1スキルにしない。** 発火句が増えるほど、ほかのスキルの説明が一覧から落ちる
   （[description 予算](2026-10-03-skill-description-budget.md)）
3. **既存のスキルに置けるなら、そこへ足す**

## OSS との比較と結論

30ほどのリポジトリを取得し、README ではなく SKILL.md・references・スクリプトの本文を読んだ（実行はしていない）。
見たのは、使う場面に合うか・更新・ライセンス・日本語・何を動かすか。

| 範囲 | 結論 | 使うもの | 理由 |
|---|---|---|---|
| AWS 全体の設計（CIDR・権限・検知・バックアップと復旧） | **置き換え** | AWS 公式 [aws/agent-toolkit-for-aws](https://github.com/aws/agent-toolkit-for-aws) の `aws-well-architected-review`（Apache-2.0・2026-12-24 更新） | 公式文書をその場で読み、根拠つきで全項目を見る。設計書だけの評価もできる。自作の一覧は古くなる |
| Active Directory | **置き換え** | [ranilojohn/claude-blue](https://github.com/ranilojohn/claude-blue) の `defensive-ad-hardening`（MIT・2026-10-25 更新） | 委任・gMSA・LAPS・krbtgt・権限の経路に加え、証明書サービスと 2026 年の RC4 廃止まで扱い、自作の6項目より広い。文書だけで何も動かさない |
| 監視・非機能要件 | **置き換え** | [mamezou/mamezou-agent-kit](https://github.com/mamezou/mamezou-agent-kit) の `observability-design`・`nfr-writer`（Apache-2.0・2026-12-26 更新） | 日本語で、ひな形・記入例・検査スクリプトがある。通知先や通知の試験、測れる目標値まで検査する |
| 設計判断の記録 | **組み合わせ** | 同じく `adr-writer` | 案の比較・劣る点・見直し条件・置き換え関係まで検査する。基本設計書には、判断の一覧とリンクだけを残す |
| 閉域の ECS・TLS の既定値・Vault Lock の保持範囲・DNS の移行 | **自作を残す** | `infra-check` | 下の「残した理由」 |
| 承認点の要約（gate-summary） | **自作を残す** | — | 同上 |
| 完了の検証（verify-fresh） | **自作を残す** | — | 同上 |

### 見送った候補

| 候補 | 理由 |
|---|---|
| [ferdinandobons/AWSBestPracticesSkill](https://github.com/ferdinandobons/AWSBestPracticesSkill)（MIT） | サービス別で出典もあり良い。ただし非公式で確認日が 2026-07-05、通常は最新の文書を見に行かない作り。公式を優先した |
| [aws-samples/sample-claude-code-plugins-for-startups](https://github.com/aws-samples/sample-claude-code-plugins-for-startups)（MIT-0） | CIDR やエンドポイントの一覧はあるが、公式の評価スキルと重なる |
| [nitinjain999/platform-skills](https://github.com/nitinjain999/platform-skills)（Apache-2.0） | Kubernetes と GitOps が中心。TLS ポリシーの例が一世代前 |
| [mukul975/Anthropic-Cybersecurity-Skills](https://github.com/mukul975/Anthropic-Cybersecurity-Skills)（Apache-2.0）・[kaandgnsh/Claude-Blue](https://github.com/kaandgnsh/Claude-Blue)（MIT） | AD が攻撃・検知・点検に細かく分かれ、設計の見直しには1本で済む方を選んだ |
| [cloudthinker-ai/CloudSkills](https://github.com/cloudthinker-ai/CloudSkills) の `dns-cutover-runbook`・[ericrisco/rsc-harness](https://github.com/ericrisco/rsc-harness) の `domains-dns`（MIT） | レコードや NS の切り替えはあるが、切り替え手順の中に DNSSEC を外す段が無い（後者は別冊に注意が1文ある）。アカウントをまたぐ Route 53 の移行も扱わない。前者はライセンスの記載が見つからない |
| [affaan-m/ECC](https://github.com/affaan-m/ECC)・[anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) の設計判断スキル | 英語で、日本語のひな形と検査がある `adr-writer` を選んだ |

### 自作を残した理由

- **infra-check** — 次を通して扱うものは、読んだスキルの本文に見つからなかった。閉域の ECS に要るエンドポイントの組と S3 への送信許可を合わせて見ること、
  IaC で TLS ポリシーを省略すると古い既定値になること、Route 53 への移行で DS を外す・待つ・替える・戻すまでの順序と、「無い」という応答のキャッシュ。
  AD・監視・全体評価の項目は消し、14項目だけにした。`cutover-plan` は当日の計画書の型なので、DNS の順序をその中身として渡す
- **gate-summary の「いちばん効く判断」** — 承認の質を扱う [shimo4228/human-gate](https://github.com/shimo4228/human-gate) は作者が 2026-08-02 に引退させ、
  [dmgrok/claude-cognitive-surrender](https://github.com/dmgrok/claude-cognitive-surrender) は承認の速さを測る実験用の CLI で、設定ファイルにフックを入れる。
  要約に採らなかった案を並べるものは見つからなかった。足すのは1行
- **verify-fresh の「誰が何に困るか」** — [Pablo-aps/prove-it](https://github.com/Pablo-aps/prove-it)（Apache-2.0）は反証の手順が優れるが、
  コードと運用向けの英語で、別の文脈の検証役には分けない。[obra/superpowers](https://github.com/obra/superpowers) の
  `verification-before-completion` は本人による確認、[danpeg/bug-hunt](https://github.com/danpeg/bug-hunt) はコードのバグ探し。
  日本語の成果物を、経緯を知らない役に全件報告させる形は残し、項目を1つ足した

**入れ方**: `aws-core` と `docs-tools` はスキルの説明の合計がそれぞれ1万字を超える（実測で約1.4万字と約1.3万字）ので、
プラグインごとではなく要るスキルだけのコピーを案内する。`aws-core` は MCP サーバーとフックも入れるため、その点でもコピーが軽い。
OSS のファイルはこのリポジトリに写していない。

## 記事ごとの行き先

| 記事 | 行き先 |
|---|---|
| [ECRとS3からのイメージプル仕組み](https://qiita.com/har1101/items/a6e5f0d2039bd0932511)・[ECSのサービス間を繋ぐ6つの繋ぎ方](https://qiita.com/sh_fukatsu/items/524a76ad04930e774829) | infra-check N1・N2 |
| [外部接続リスク分類](https://qiita.com/Figure_Skate_IT/items/f917292498925c99fe8b) | infra-check N4・N5（N5 は記事だけが根拠） |
| [なぜDNSは難しいと言われるのか？](https://x.com/tss_ontap_o/status/2016304836086784155) | infra-check D1〜D6（順序と日数は公式文書が主） |
| [ポスト量子暗号入門](https://speakerdeck.com/yama3133/ima-nusun-de-atode-toku-ni-sonaeru-aws-no-posuto-ryoushi-angou-nyuumon)・[耐量子暗号移行](https://speakerdeck.com/sato4mi/ima-kara-hajimeru-aws-kankyou-no-angou-ikou-posuto-ryoushi-jidai-ni-sonaeru) | infra-check S1・S2 |
| [AWS Summit A107-1](https://pages.awscloud.com/rs/112-TZM-766/images/AWS-Summit-Japan-2026_A107_1.pdf)（ランサムウェア） | infra-check S3、残りは `aws-well-architected-review` |
| [AWS VPC設計の基本と実践](https://note.com/ren_webstep/n/ne044ab966f7f)・[AWSキー漏洩によるアカウント制限](https://speakerdeck.com/morizo_1984/aws-ni-tomerareru-kakugo-shi-temasu-ka) | `aws-well-architected-review` |
| [Active Directory の保護](https://speakerdeck.com/eurekaberry/active-directory-nobao-hu) | `defensive-ad-hardening` |
| [監視のベストプラクティス](https://ops-today.com/topics-174/) | `observability-design` |
| [要件定義のコツ](https://dev.classmethod.jp/articles/requirements-definition-tips-with-examples/) | `nfr-writer` と、design-docs の「現行踏襲を書かない」「仮定で進めるものに期限」 |
| [AIに設計を書かせるだけで、理解負債と実装漏れが激減した話](https://zenn.dev/peoplex_blog/articles/58d1235f59f88a) | `adr-writer` と、design-docs の「設計判断と理由」。checker は理由の抜けだけを見る |
| [AI-DLC で認知的降伏に抗うチームづくり](https://speakerdeck.com/yuukiyo/building-teams-that-resist-cognitive-surrender-in-ai-dlc) | gate-summary の「いちばん効く判断」 |
| [仕様書に書けない品質をどう扱うか](https://share.google/CoYR0Bb0oyyIhXI5E)・[AI開発で認知負荷を下げるささやかな工夫](https://zenn.dev/choimake/articles/ai-dev-cognitive-load-tips) | verify-fresh の「誰が・いつ・何に困るか」。全件を出す決まりは変えない |

## 取り込まなかったもの

| 記事 | 理由 |
|---|---|
| [nihongo](https://github.com/AnIT012/nihongo)・[目が滑る文を直す](https://x.com/koder_dev/status/2132053667423605107) | 直した前後で数値や否定が変わったかまで検査する nihongo（MIT）があるので、README の「持たないもの」から案内する |
| [コードレビュー支援ツールの運用設計](https://tech.cygames.co.jp/archives/11637/)・[BUGMAP](https://developers.cyberagent.co.jp/blog/archives/63983/)・[AI4役の業務アプリ](https://powerdaaps.hatenablog.com/entry/2026/07/26/204536)・[暗黙知とLLM](https://dev.classmethod.jp/articles/why-tacit-knowledge-cannot-be-documented/) | 評価済み（[10-03](2026-10-03-tsundoku-claude-code-16-items-adoption.md)・[10-06](2026-10-06-tsundoku-agent-14-items-adoption.md)）。結論は変わらない |
| [DynamoDBのベクトル検索](https://zenn.dev/tosuri13/articles/567f25a4f3e9b5)・AgentCore と Bedrock の記事 | DynamoDB の注意は AWS 公式の `amazon-dynamodb` にもっと詳しくある。AgentCore は AWS 公式の `aws-agents` が扱い、変化も速い |
| [CDK社内ライブラリ](https://speakerdeck.com/gotok365/aws-summit-japan-2026)・[閉域のオンプレADをGitHub Actionsで操作する](https://techblog.zozo.com/entry/new-employee-account-automation)・[LINEヤフーAIOps](https://speakerdeck.com/lycorptech_jp/20260319a) | 事例としては良いが、毎回の設計で照合する項目にならない |
| [資料のストーリーライン](https://note.com/yusuke_motoyama/n/n512eaf54cbb9) | 読めたのは途中まで。スライドの構成はこのリポジトリの設計書スキルの範囲外 |
| Copilot の使い方、AI らしい HTML・スライドの直し方 | Claude Code の設計・レビューの場面で効かない。見た目は公式の `frontend-design` がある |
| 会員限定・画像だけで本文を読めなかった記事 | 中身を確かめられない |

## 確認できなかったこと

- infra-check の項目が、実際の AWS 環境で正しく当たるか（実環境では試していない）
- スキルが狙いどおりに発火するか。発火ケースは [`triggers.md`](../evals/triggers.md) に足したが、書いた環境で
  `claude plugin eval` を動かせず未実施
- 案内した OSS のスキルを実際に動かしたときの出来。本文を読んだだけで、入れても動かしてもいない
