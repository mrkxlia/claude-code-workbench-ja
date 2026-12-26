# infra-check — 閉域と DNS 移行の落とし穴の照合

AWS の閉域構成と DNS 移行の設計書・手順書・IaC を、見落としやすい具体的な点と照合する Claude Code スキルです。
設計を書く前には条件として織り込み、書いた後には不足を根拠と出典つきで挙げます。

## なぜ必要か

AWS 全体の評価や Active Directory の点検には、良い OSS のスキルがあります。このプラグインは、それらの中に見つからなかった次の点だけを持ちます。

- **組み合わせが足りないと動かない** — インターネットに出ない ECS に要るエンドポイントの組と、S3 への送信許可
- **書かないと古い既定値になる** — IaC で省略した ALB・NLB の TLS ポリシー
- **順序を間違えると止まる** — NS の TTL を下げずに替える、DNSSEC の DS を残したまま替える
- **置いただけで閉じたと思ってしまう** — VPC エンドポイント

## 使い方

```
/infra-check docs/design/basic-design-network.md
/infra-check infra/lib/
```

頼み方は自然文でも構いません（「閉域で ECS を動かす構成を作って」「DNS を Route 53 へ移す手順を作って」）。
`pipeline` の `design-docs` で AWS・DNS の設計書を書くときは、整合の検査の前にこのスキルが使われます。
照合する項目は [`checks.md`](skills/infra-check/references/checks.md) にあります。

- 環境を変えません。実環境との照合を頼まれたときも、読むだけのコマンドに限ります
- 書かれていないことを「満たす」にしません。確かめられなかったことは最後に並べます
- 出典を「公式」（公式文書で確かめた）と「記事」（記事だけが根拠）に分けています

## 一緒に使う OSS のスキル

| やりたいこと | 使うもの | 注意 |
|---|---|---|
| AWS 全体の評価（権限・検知・バックアップ・CIDR など） | AWS 公式 [agent-toolkit-for-aws](https://github.com/aws/agent-toolkit-for-aws) の `aws-well-architected-review`（Apache-2.0） | 公式文書をその場で読みに行く。設計書だけでも評価できる |
| Active Directory の点検と強化 | [claude-blue](https://github.com/ranilojohn/claude-blue) の `defensive-ad-hardening`（MIT） | 英語の文書だけ。例に出る診断ツールは、許可を得た自分の環境だけで使う |
| 設計判断の記録・非機能要件・監視設計・切り替え計画 | [mamezou-agent-kit](https://github.com/mamezou/mamezou-agent-kit) の `adr-writer`・`nfr-writer`・`observability-design`・`cutover-plan`（Apache-2.0） | 日本語。検査スクリプトは Python 標準ライブラリだけで、通信しない |

`aws-core` と `docs-tools` はプラグインごと入れると、どちらもスキルの説明だけで1万字を超え、ほかのスキルの説明が省かれやすくなります。
`aws-core` には AWS の MCP サーバーとフックも付いてきます。要るスキルだけをコピーするのが軽い入れ方です（ターミナルや Git Bash で実行）:

```bash
git clone --depth 1 https://github.com/aws/agent-toolkit-for-aws
git clone --depth 1 https://github.com/mamezou/mamezou-agent-kit
git clone --depth 1 https://github.com/ranilojohn/claude-blue
mkdir -p ~/.claude/skills
cp -r agent-toolkit-for-aws/skills/core-skills/aws-well-architected-review ~/.claude/skills/
cp -r mamezou-agent-kit/plugins/docs-tools/skills/{adr-writer,nfr-writer,observability-design,cutover-plan} ~/.claude/skills/
cp -r claude-blue/Skills/active-directory/defensive-ad-hardening ~/.claude/skills/
```

更新は自動では届きません。新しくしたいときは、もう一度取得してコピーします。

## 限界

- 一覧は網羅ではありません。何も出なくても、安全や適合の証明にはなりません
- 既定値は変わります。一覧の冒頭に確認日があり、変わりやすい項目には【変わる】と付けています

## 導入

```
/plugin marketplace add mrkxlia/claude-code-workbench-ja
/plugin install infra-check@workbench-ja
```

コピーして使うときは `cp -r plugins/infra-check/skills/* .claude/skills/` です。

## 出典

[MIT License](../../LICENSE)。各記事の内容を自分の言葉で照合項目に直したもので、文章やコードは写していません。
元の記事は一覧の各項目に、OSS との比較は
[決定記録](../../docs/decisions/2026-12-26-bookmark-articles-to-skills.md) にあります。
