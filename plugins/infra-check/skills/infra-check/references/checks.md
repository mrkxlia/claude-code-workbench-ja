# 照合項目

確認日: 2026-12-26。「公式」は公式文書で確かめたもの、「記事」は記事だけが根拠のもの。

## 目次

- 閉域とエンドポイント: N1〜N5
- 既定値と、あとから戻せない設定: S1〜S3
- DNS の移行: D1〜D6

## 閉域とエンドポイント

### N1 インターネットに出ない ECS に、必要なエンドポイントが揃っている

- **見る**: NAT も IGW も無いサブネットで ECS を動かすとき、次が全部あるか
  - Fargate（1.4.0 以降）: `ecr.api`・`ecr.dkr`・S3（ゲートウェイ型）。`awslogs` を使うなら `logs`
  - EC2 起動タイプ: 上に加えて `ecs`・`ecs-agent`・`ecs-telemetry`
  - インターフェース型のセキュリティグループが 443 の受信を許し、`ecr.dkr` のプライベート DNS が有効
- **困ること**: タスクが起動しない。プルスルーキャッシュは最初の1回だけインターネットへの経路が要る
- **補足**: マネージドインスタンスでも `ecs` 系の3つが要ったという報告がある（記事）。シークレットや SSM を使うなら、そのエンドポイントも足す
- **出典**: 公式 [ECR の VPC エンドポイント](https://docs.aws.amazon.com/AmazonECR/latest/userguide/vpc-endpoints.html)・[ECS の VPC エンドポイント](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/vpc-endpoints.html)／記事 [6つの繋ぎ方の実測実験](https://qiita.com/sh_fukatsu/items/524a76ad04930e774829)

### N2 送信を絞ったセキュリティグループが、S3 への 443 を許している

- **見る**: タスクやインスタンスの送信ルールを絞っているとき、S3 のマネージドプレフィックスリスト宛ての 443 があるか。NACL を絞っているなら S3 の IP 範囲も許しているか（NACL はプレフィックスリストを参照できない）
- **困ること**: ECR のイメージの中身は S3 から落ちてくる。エンドポイントを揃えても `CannotPullContainerError`（S3 の IP への i/o timeout）で起動しない
- **出典**: 公式 [S3 のゲートウェイエンドポイント](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-s3.html)／記事 [ECRとS3からのイメージプル仕組みとVPCエンドポイント](https://qiita.com/har1101/items/a6e5f0d2039bd0932511)

### N3 VPC の外からゲートウェイ型エンドポイントを使う前提になっていない

- **見る**: オンプレミス・別の VPC・Transit Gateway の先から、S3 や DynamoDB へ閉域で届かせる設計がゲートウェイ型になっていないか
- **困ること**: ゲートウェイ型は作った VPC の中からしか使えず、届かない
- **直し方**: その経路だけインターフェース型にする（有料）
- **出典**: 公式 [S3](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-s3.html)・[DynamoDB](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-ddb.html)

### N4 「エンドポイントを置いた」を「外から使えない」と書いていない

- **見る**: S3・DynamoDB などを閉域と呼ぶとき、アクセスを絞るポリシーがあるか
- **困ること**: エンドポイントは内側からの私道を作るだけで、外からの入口は閉じない。鍵が漏れれば外から読める
- **直し方**: `aws:SourceVpce` や `aws:SourceVpc` の条件で経路を絞る。エンドポイントポリシーも既定の全許可から絞る。Deny で絞ると、コンソールやほかのサービスからの操作も止まるので、運用の経路を先に決めて検証環境で試す
- **出典**: 公式 [DynamoDB のゲートウェイエンドポイント](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-ddb.html)／記事 [AWSネットワーク関連サービスの外部接続リスク分類](https://qiita.com/Figure_Skate_IT/items/f917292498925c99fe8b)

### N5 VPC の図に出てこない「外への口」を挙げている

- **見る**: VPC の外で動く CodeBuild・Lambda・SageMaker、ダッシュボードの共有リンクや公開設定（CloudWatch・OpenSearch・QuickSight・Grafana）、パブリックに置いた RDS が、外部接続の一覧に入っているか
- **困ること**: 「VPC は閉じている」で審査を通しても、データの出口や閲覧の入口が別に残る
- **出典**: 記事 [外部接続リスク分類](https://qiita.com/Figure_Skate_IT/items/f917292498925c99fe8b)

## 既定値と、あとから戻せない設定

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

### S3 Vault Lock のモードと保持期間を、戻せないことを踏まえて決めている

- **見る**: ガバナンスとコンプライアンスのどちらか、猶予日数、最短・最長の保持日数、既存のバックアップ計画の保持日数がその範囲に入っているか
- **困ること**: コンプライアンスモードは猶予（3日以上）を過ぎると、root も AWS も外せない。範囲外の保持日数のジョブは失敗する。無期限で保存したものは費用がずっと続く
- **直し方**: まずガバナンスか、長い猶予で試す。確定する日と、確定してよいと判断する人を設計書に書く
- **出典**: 公式 [AWS Backup Vault Lock](https://docs.aws.amazon.com/aws-backup/latest/devguide/vault-lock.html)

## DNS の移行

使用中のドメインは、順序を間違えると長く引けなくなる。手順書がこの順になっているかを見る:
**棚卸し → 移行先にレコードを作る → NS の TTL を下げる → DS を外す → 待つ → NS を替える → 見張る → TTL を戻す → DNSSEC を戻す**

### D1 レコードの棚卸しがあり、移行先と突き合わせている

- **見る**: 現在の全レコードの一覧と、作った後に両方へ問い合わせて比べる手順があるか。移行先の NS と SOA を旧側の値で上書きしていないか
- **困ること**: メール（MX・SPF・DKIM）や証明書の検証用レコードは、抜けても切り替え後しばらく気づかない
- **出典**: 公式 [使用中のドメインを Route 53 へ移す](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/migrate-dns-domain-in-use.html)

### D2 NS の TTL を先に下げ、古い TTL の分だけ待っている

- **見る**: NS の TTL（よくある値は 172800 秒＝2日）を、旧側と Route 53 の両方で 60〜900 秒に下げ、**下げる前の TTL の分だけ待ってから** NS を替えるか
- **困ること**: 下げずに替えると、問題が起きても最大2日間、古い側へ問い合わせる利用者が残り、戻すのにも同じだけかかる
- **出典**: 公式 [同上](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/migrate-dns-domain-in-use.html)

### D3 DNSSEC を使っているなら、DS を先に外す

- **見る**: 今の DNSSEC の有無を調べる手順があり、有効なら親ゾーンから DS を外して待ってから NS を替え、移行後に新しい鍵で入れ直すか
- **困ること**: DS が残ったまま替えると、検証するリゾルバからはドメインごと引けなくなる
- **出典**: 公式 [同上](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/migrate-dns-domain-in-use.html)

### D4 戻す条件と戻し方が決まっていて、旧ゾーンをすぐ消さない

- **見る**: 替える前の NS を控える、何を見てどうなったら戻すか、誰が判断するか。旧ゾーンを NS の変更から48時間以上残すか
- **困ること**: 旧ゾーンを先に消すと、古い NS を覚えているリゾルバから引けなくなる
- **出典**: 公式 [ホストゾーンを別の AWS アカウントへ移す](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/hosted-zones-migrating.html)

### D5 「無い」という答えも覚えられることを踏まえている

- **見る**: レコードを作る前にその名前を引く手順（監視・疎通確認・先行公開）になっていないか
- **困ること**: 「存在しない」という答えも、SOA の最小 TTL と SOA レコード自身の TTL の短いほうの間キャッシュされる。作った直後に「まだ引けない」が起きる
- **直し方**: 先にレコードを作ってから確認する。確認は権威サーバーを直接指定（`dig @<NS> <名前>`）してから、普段のリゾルバで行う
- **出典**: 公式 [NS と SOA レコード](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/SOA-NSrecords.html)／記事 [なぜDNSは難しいと言われるのか？](https://x.com/tss_ontap_o/status/2016304836086784155)

### D6 Route 53 のアカウントをまたぐ移行で、写すだけでは動かないものを挙げている

- **見る**: 次が手順にあるか
  - 同じゾーン内を指すエイリアスは `HostedZoneId` を新しいゾーンに変え、指す先より後に作る。ALB などを指すエイリアスの ID は変えない
  - ヘルスチェックとトラフィックポリシーは作り直す
  - 移行中はレコードを変えない。変えるなら両方のゾーンに入れる
  - DNS 検証の証明書更新が移行期間に重ならない
- **出典**: 公式 [ホストゾーンを別の AWS アカウントへ移す](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/hosted-zones-migrating.html)
