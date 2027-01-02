# 2027-01-02 — 人に見せる資料に、文直し・見た目・前の直しの使い回しを足す

pipeline 7.4.0。[`2027-01-02-presentation-flow`](2027-01-02-presentation-flow.md) の続き。

## 結論

依頼者が選んだ記事と道具を「そのまま使えればそのまま使い、使えないなら要素だけ入れる」で見て、資料作りに使う分を入れた。
外の道具は同梱せず、入っていれば呼ぶ。

| 元 | 扱い | 入れた所 |
|---|---|---|
| AI で失敗しがちな HTML | 要素だけ | `slide-look.md` の「色と余白」。片側だけ線の付いた箱・グラデーション・飾りの数字を使わない |
| 目が滑る AI の文章 | 要素だけ | `wording.md` の「直す所」。体言止めの禁止は入れない（前に試して不自然になった） |
| [nihongo](https://github.com/AnIT012/nihongo)（MIT） | あれば呼ぶ | `wording.md` の手順2 |
| Copilot で認知負荷を減らす | 要素だけ | `wording_diff.py` が、前と後の違いに色を付けた HTML を作る。直した理由を色で示す形は入れない（画面が増える） |
| [Spec-Driven Presentation Maker](https://github.com/aws-samples/sample-spec-driven-presentation-maker)（MIT-0） | あれば呼ぶ | `presentation.md` の「会社の PowerPoint テンプレート」 |
| 自分で良くなる AI の設計 | 要素だけ | `presentation.md` の「前に直してもらった所」。伝え忘れも、公開リポジトリに入らないように `~/.claude/task-pipeline-fixes.md` へ移した |
| Claude Code の使い方の見直し | 要素だけ | 下の「強い言い方の点検」 |
| [japanese-tech-writing](https://gist.github.com/k16shikano/fd287c3133457c4fd8f5601d34aa817d) | 要素だけ | 推測を言い切りに変えない決まり |

リンクとライセンスの一覧は [pipeline の README](../../plugins/pipeline/README.md) の「ライセンス・出典」に置く。次から足すときの決まりは CLAUDE.md の規約9に書いた。

記事・投稿と gist は、作業した環境から開けなかった。依頼の文と、依頼者の別のセッションが元を読んで渡した要点から書いた。
nihongo は README とライセンス、Spec-Driven Presentation Maker は README だけを読み、どちらも動かしていない。

## 強い言い方の点検

直した所（動きは変わらない）: researcher の「毎回、例外なく」の行、deliverable-builder の「絶対に触れない」、task-pipeline の「重要:」、pipeline-setup の「捏造してはならない」。

変えずに残した所（動きが変わりうる）: 承認を飛ばさないための「絶対に Phase 3／4 に進まない」「STOP.」。弱めるなら、承認前の書き込みを止めるフックと入れ替えるのがよい。

## 動かして確かめたこと

架空の「備品の貸し出し」で、依頼者役は別の Claude（`claude -p`、Sonnet）。

| 確かめたこと | 結果 |
|---|---|
| 仕上げの文直し（軽い、HTML 5枚） | わざと混ぜた「適切に」「様々な」などが全部消え、色つきの比較が残った。見る回数は2回のまま（直しを頼んだので、仕上げの画面を1回出し直した） |
| 直しをためる | 「いちばん新しい月だけ色を変えて。次からもそうして」が、会社名や中身を含まない1行で残った |

比較表で「①②」が「12」に化けたので、全角の数字だけを半角にするように直し、テストを足した。

### 動かしていない所

- nihongo・Spec-Driven Presentation Maker が入っているとき。会社の PC に入れられるか
- ためた直しを、次の資料の最初の案に使う所
- グラデーション・改行・言い直し・主語・「失効」の印の決まり（上の試しのあとに足した）
- 本物の依頼者、Windows、Sonnet 以外のモデル
