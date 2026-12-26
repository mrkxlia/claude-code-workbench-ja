# セキュリティ・復旧・Active Directory の照合項目

確認日: 2026-12-26。「公式」は公式文書で確かめたもの、「記事」は記事だけが根拠のもの。

## 目次

- 通信と認証: S1〜S5
- バックアップと復旧: R1〜R4
- Active Directory: A1〜A6

## 通信と認証

### S1 ALB・NLB の TLS ポリシーを IaC に明記している 【変わる】

- **見る**: HTTPS リスナーに `SslPolicy`（Terraform は `ssl_policy`、CDK は `sslPolicy`）の指定があるか
- **困ること**: コンソールで作ると新しいポリシーが選ばれるが、CLI・CloudFormation・CDK で省略すると `ELBSecurityPolicy-2016-08` になり、TLS 1.0 と 1.1 も受け付け、TLS 1.3 は使えない。画面で作った検証環境と IaC の本番で差が出る
- **直し方**: 公式の推奨（確認日時点で `ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09`）を明記する。古い端末がつなぐなら、先に接続元の TLS を調べる
- **出典**: 公式 [ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/describe-ssl-policies.html)・[NLB](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/describe-ssl-policies.html) のセキュリティポリシー

### S2 長く秘密にするデータの通信で、耐量子暗号への移行を考えている

- **見る**: 10年単位で秘密を守るデータがあるか。あるなら、TLS を終わらせている場所の棚卸しと優先順位があるか
- **困ること**: いま盗んで保存し、将来の計算機で解く攻撃には、後からの対策が効かない。耐量子の鍵交換は TLS 1.3 でしか使えない
- **直し方**: 棚卸し → 優先順位 → AWS 側のポリシー変更の順に進める。途中の古いファイアウォールや DPI が大きくなった ClientHello を落とすことがあるので、拠点からの疎通を試す。秘密にする期間が短いなら「対応しない」と理由を書けばよい
- **出典**: 公式 [ALB のセキュリティポリシー](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/describe-ssl-policies.html)／記事 [AWSのポスト量子暗号入門](https://speakerdeck.com/yama3133/ima-nusun-de-atode-toku-ni-sonaeru-aws-no-posuto-ryoushi-angou-nyuumon)・[今から始めるAWS環境の耐量子暗号移行](https://speakerdeck.com/sato4mi/ima-kara-hajimeru-aws-kankyou-no-angou-ikou-posuto-ryoushi-jidai-ni-sonaeru)

### S3 長期のアクセスキーを使わない設計になっている

- **見る**: `AWS::IAM::AccessKey`・`aws_iam_access_key`・`AKIA` で始まる文字列、CI の固定キー。残すなら、理由・持ち主・無効にする期限
- **困ること**: 使っていない鍵が漏れて生成 AI の API を大量に使われ、AWS に一部のサービスを1日以上止められたという事例がある（一部脚色ありと断りのある発表）
- **直し方**: 人は IAM Identity Center か `aws login`、CI は OIDC、ワークロードはロール。使わないリージョンと高額なサービスは SCP で止める。環境ごとにアカウントを分け、止められる範囲を小さくする
- **出典**: 記事 [AWSキー漏洩によるアカウント制限の実態とセキュリティ対策](https://speakerdeck.com/morizo_1984/aws-ni-tomerareru-kakugo-shi-temasu-ka)

### S4 検知が、動ける人に届くところまで設計されている

- **見る**: GuardDuty などを「有効にする」で終わらず、重大な検知の通知先・当番・最初の手順・届くことの試験があるか
- **困ること**: S3 の事例では、検知のメールは出ていたのに誰も気づかなかった。GuardDuty は同じ検知の再通知を既定で6時間ごとにまとめるので、1通目を逃すと気づくのが遅れる
- **直し方**: 重大なものはメールだけにせず、チャットと当番の呼び出しへ流す。再通知の間隔は管理アカウントで15分か1時間に縮められる。費用の異常検知は遅れて届くので、検知の代わりにしない
- **出典**: 公式 [GuardDuty の検出結果と EventBridge](https://docs.aws.amazon.com/guardduty/latest/ug/guardduty_findings_eventbridge.html)／記事 [キー漏洩の実態](https://speakerdeck.com/morizo_1984/aws-ni-tomerareru-kakugo-shi-temasu-ka)

### S5 共有の API キーで、利用者ごとの権限と記録を失っていない

- **見る**: AI エージェントや連携基盤が、全員分を1つのキーで外部サービスにつないでいないか。受け取ったトークンをそのまま次へ渡していないか
- **困ること**: 誰が使っても同じ権限になり、誰の操作か後から分からない
- **直し方**: 利用者の同意で得たトークンを使うか、同じ ID 基盤の中なら宛先ごとのトークンに交換する
- **出典**: 記事 [AgentCore Gatewayで考えるユーザーの権限でのOAuth連携](https://speakerdeck.com/hironobuiga/20261219-ai-builders-day-agentcore-gateway-oauth)

## バックアップと復旧

### R1 本番の管理者が乗っ取られても、消せない写しが残る

- **見る**: 変更も削除もできない写しが、本番と別のアカウントにあり、本番の管理者の権限では触れないか
- **困ること**: 同じ管理者で本番とバックアップの両方を消せると、ランサムウェアや操作の誤りで両方なくなる
- **出典**: 公式 [REL09-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp05.html)／記事 [AWS Summit A107-1 ランサムウェア対策](https://pages.awscloud.com/rs/112-TZM-766/images/AWS-Summit-Japan-2026_A107_1.pdf)

### R2 Vault Lock のモードと保持期間を、戻せないことを踏まえて決めている

- **見る**: ガバナンスとコンプライアンスのどちらか、猶予日数、最短・最長の保持日数、既存のバックアップ計画の保持日数がその範囲に入っているか
- **困ること**: コンプライアンスモードは猶予（3日以上）を過ぎると、root も AWS も外せない。範囲外の保持日数のジョブは失敗する。無期限で保存したものは費用がずっと続く
- **直し方**: まずガバナンスか、長い猶予で試す。確定する日と、確定してよいと判断する人を設計書に書く
- **出典**: 公式 [AWS Backup Vault Lock](https://docs.aws.amazon.com/aws-backup/latest/devguide/vault-lock.html)

### R3 復元を実際に試し、戻すデータが安全かも確かめる

- **見る**: 復元試験の頻度・手順・かかった時間の記録。どの時点へ戻すかを、侵入の時期から選ぶ手順
- **困ること**: 取得の成功は、戻せることの証拠にならない。いちばん新しいバックアップがもう汚れていることもある
- **直し方**: まず1回、別の環境へ戻して時間を測り、RTO と比べる。復旧後に使っていた認証情報を入れ替える手順も入れる
- **出典**: 公式 [REL09-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp05.html)／記事 [A107-1](https://pages.awscloud.com/rs/112-TZM-766/images/AWS-Summit-Japan-2026_A107_1.pdf)

### R4 データだけでなく、環境も作り直せる

- **見る**: ネットワーク・IAM・DNS・暗号鍵・設定を作り直す手段（IaC か手順書）があるか。暗号鍵が別アカウントの復元先から使えるか
- **困ること**: データが戻っても載せる場所が無い、鍵が無くて読めない
- **出典**: 記事 [A107-1](https://pages.awscloud.com/rs/112-TZM-766/images/AWS-Summit-Japan-2026_A107_1.pdf)

## Active Directory

侵害は、正規のアカウントと設定の不備をつないで広がる。人の一覧ではなく、**一般のアカウントから Domain Admins までの道**が残っていないかを見る。

### A1 特権を持つアカウントと、特権へ届く権限を洗い出している

- **見る**: 特権グループの人数と理由に加え、特権グループの権限変更（WriteDACL）、特権アカウントのパスワードリセット、ディレクトリの複製（DCSync）、AdminSDHolder、GPO の編集ができる一般アカウント
- **困ること**: グループに入っていなくても、これらの権限があれば特権を取れる
- **直し方**: 要らない権限を外す。関係は BloodHound や PingCastle のような図で見る道具で確かめる（使うのは、許可を得た自分の環境だけ）
- **出典**: 公式 [アカウントのセキュリティ態勢評価](https://learn.microsoft.com/en-us/defender-for-identity/security-posture-assessments/accounts)／記事 [Active Directory の保護](https://speakerdeck.com/eurekaberry/active-directory-nobao-hu)

### A2 サービスアカウントが、人が決めた長生きのパスワードで動いていない

- **見る**: gMSA にできるか、特権グループに入っていないか、特権アカウントに SPN が付いていないか
- **困ること**: SPN の付いたアカウントは、一般ユーザーが暗号化された情報を取り出し、手元で時間をかけてパスワードを割り出せる
- **出典**: 公式・記事とも A1 と同じ

### A3 制約のない委任が残っていない

- **見る**: 制約なしの委任を使うサーバーとその理由。特権アカウントに「委任できない」設定があるか
- **困ること**: そのサーバーが取られると、接続してきた管理者になりすまされる
- **直し方**: 宛先を限った委任かリソースベースの委任に変える
- **出典**: 公式・記事とも A1 と同じ

### A4 端末のローカル管理者パスワードが、台ごとに違う

- **見る**: Windows LAPS の適用範囲と、パスワードを読める人
- **困ること**: 共通だと、1台取られた時点で全台に入られる
- **出典**: 公式・記事とも A1 と同じ

### A5 krbtgt のリセットを、2回・間隔つきで手順にしている

- **見る**: 定期と侵害時の手順に、10時間以上あけて2回とあるか（チケットの最長有効期間を延ばしているなら、それより長く）
- **困ること**: 直前のパスワードも有効なので、1回では古い鍵で作ったチケットを止められない。ほかの侵入経路が残っていれば、2回変えても取り直される
- **出典**: 公式 [krbtgt のパスワードのリセット](https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/manage/forest-recovery-guide/ad-forest-recovery-reset-the-krbtgt-password)

### A6 AD を操作する自動化が、壊しても小さく済む

- **見る**: 実行アカウントの権限を対象の OU に絞っているか、前日などに空実行で差分を見るか、2回流しても同じ結果になるか、定義の変更に人のレビューがあるか、社内へ入る穴を開けずに動くか
- **困ること**: 一括処理の誤りは全社員のログインに響く
- **出典**: 記事 [閉域のオンプレADをGitHub Actionsで操作する](https://techblog.zozo.com/entry/new-employee-account-automation)
