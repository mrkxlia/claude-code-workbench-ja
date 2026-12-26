# infra-check — インフラ設計の見落としの照合

AWS・DNS・Active Directory の設計書・移行手順書・IaC を、見落としやすい点の一覧と照合する Claude Code スキルです。
設計を書く前には条件として織り込み、書いた後には不足を根拠と出典つきで挙げます。

## なぜ必要か

良い記事を読んでも、いざ設計するときには思い出せません。思い出せないまま進むと困るのは、次のような点です。

- **作ってから変えにくい** — つなぐ相手と重なった CIDR、解除できない Vault Lock
- **順序を間違えると止まる** — NS の TTL を下げずに替える、DNSSEC の DS を残したまま替える
- **置いただけで安心してしまう** — VPC エンドポイント、GuardDuty、取得だけしているバックアップ
- **書かないと古い既定値になる** — IaC で省略した ALB の TLS ポリシー

このスキルは、こうした点を記事と公式文書から一覧にし、関係する設計の作業中に発動します。

## 使い方

```
/infra-check docs/design/basic-design-network.md
/infra-check infra/lib/
```

頼み方は自然文でも構いません（「閉域で ECS を動かす構成を見て」「DNS を Route 53 へ移す手順を作って」）。
`pipeline` の `design-docs` で AWS・DNS・AD の設計書を書くときは、整合の検査の前にこのスキルが使われます。

一覧は対象に関係するものだけを読みます。

| 一覧 | 中身 |
|---|---|
| [`network-dns.md`](skills/infra-check/references/network-dns.md) | CIDR・閉域の ECS・エンドポイント・外への口・サービス間の接続・DNS の移行 |
| [`security-recovery.md`](skills/infra-check/references/security-recovery.md) | TLS・長期キー・検知の届き方・バックアップと復旧・Active Directory |
| [`operations.md`](skills/infra-check/references/operations.md) | 監視・ログ・非機能要件・クォータ・IaC の共通部品 |

## 守っていること

- 環境を変えません。実環境との照合を頼まれたときも、読むだけのコマンドに限ります
- 書かれていないことを「満たす」にしません。確かめられなかったことは最後に並べます
- 出典を「公式」（公式文書で確かめた）と「記事」（記事だけが根拠）に分けています

## ほかの道具との使い分け

| やりたいこと | 使うもの |
|---|---|
| 全項目の評価・点数・改善の優先順位 | AWS 公式 [aws/agent-toolkit-for-aws](https://github.com/aws/agent-toolkit-for-aws) の `aws-well-architected-review` |
| Route 53・Transit Gateway・CloudFront などの実際の設定作業 | 同じリポジトリの `aws-core` |
| 設計書の章立てを揃える | [`pipeline`](../pipeline/) の `/design-docs` |
| **設計の途中で、見落としやすい点だけを日本語で確かめる** | **本プラグイン** |

## 限界

- 一覧は網羅ではありません。何も出なくても、安全や適合の証明にはなりません
- 既定値や料金は変わります。一覧の冒頭に確認日があり、変わりやすい項目には【変わる】と付けています

## 導入

```
/plugin marketplace add mrkxlia/claude-code-workbench-ja
/plugin install infra-check@workbench-ja
```

コピーして使うときは `cp -r plugins/infra-check/skills/* .claude/skills/` です。

## 出典

[MIT License](../../LICENSE)。各記事の内容を自分の言葉で照合項目に直したもので、文章やコードは写していません。
元の記事は一覧の各項目に、選んだ理由と見送ったものは
[決定記録](../../docs/decisions/2026-12-26-bookmark-articles-to-skills.md) にあります。
