#!/usr/bin/env python3
"""文を直す前と後を比べ、意味が変わった疑いのある所を挙げ、違いに色を付けた HTML を作る。

使い方: python3 wording_diff.py 前 後 [-o 出力.html]
前と後は .txt / .md / .html。疑いがあれば終了コード 1、無ければ 0。標準ライブラリだけで動く。
固有名詞は機械では見分けられないので、ここでは見ない（レビュー役が見る）。
"""
import argparse
import difflib
import html
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

NUMBER = re.compile(r"\d+(?:[.:/]\d+)*\s*(?:か月|ヶ月|時間|万円|億円|[%年月日時分秒円件人台点枚回本社名倍割週])?")
# 増えても減っても、言い切りの強さや条件が変わる言葉
STRENGTH = [
    "【仮】", "未確認", "未定", "未集計", "見込み", "推測", "予想", "可能性", "かもしれ", "と思われ", "と考えられ",
    "はず", "おそらく", "必ず", "絶対", "すべて", "全部", "だけ", "のみ", "以上", "以下", "未満", "まで", "最大", "最低",
    "約", "ほぼ", "予定", "ない", "ません",
]
# 全角の数字だけを半角にそろえる（①② まで数字に変えないよう、NFKC は使わない）
WIDE = str.maketrans("０１２３４５６７８９，．％", "0123456789,.%")
BLOCK = {"p", "div", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "br", "section", "text", "figcaption"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(re.sub(r"\s+", " ", data))


def read_lines(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    if Path(path).suffix.lower() in (".html", ".htm"):
        parser = _Text()
        parser.feed(text)
        parser.close()
        text = "".join(parser.out)
    text = text.translate(WIDE)
    return [line.strip() for line in text.splitlines() if line.strip()]


def facts(lines):
    text = re.sub(r"(?<=\d),(?=\d{3})", "", "\n".join(lines))
    numbers = Counter(re.sub(r"\s", "", m.group()) for m in NUMBER.finditer(text))
    return numbers, Counter({w: text.count(w) for w in STRENGTH if w in text})


def changes(before, after):
    """(種類, 言葉, 前の数, 後の数) を返す。"""
    found = []
    for kind, old, new in zip(("数字", "言い切りの強さ"), facts(before), facts(after)):
        found += [(kind, w, old[w], new[w]) for w in sorted(set(old) | set(new)) if old[w] != new[w]]
    return found


def _mark(old, new):
    left, right = [], []
    for op, a, b, c, d in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        x, y = html.escape(old[a:b]), html.escape(new[c:d])
        left.append(x if op == "equal" else f"<del>{x}</del>" if x else "")
        right.append(y if op == "equal" else f"<ins>{y}</ins>" if y else "")
    return "".join(left), "".join(right)


def _pairs(old, new):
    """直した行を、似ている行どうしで組にする（1行を分けたり消したりしても、ずれないように）。"""
    i = 0
    for line in new:
        scores = [difflib.SequenceMatcher(None, o, line, autojunk=False).ratio() for o in old[i:]]
        if scores and max(scores) >= 0.3:
            j = i + scores.index(max(scores))
            for o in old[i:j]:
                yield o, ""
            yield old[j], line
            i = j + 1
        else:
            yield "", line
    for o in old[i:]:
        yield o, ""


def render(before, after, found):
    rows = []
    for op, a, b, c, d in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if op != "equal":
            rows += ["<tr><td>%s</td><td>%s</td></tr>" % _mark(o, n) for o, n in _pairs(before[a:b], after[c:d])]
    notes = "".join(f"<li>{k}「{html.escape(w)}」: {x} → {y}</li>" for k, w, x, y in found)
    warn = f"<p>意味が変わった疑いのある所（数えた数）</p><ul>{notes}</ul>" if found else "<p>数字と言い切りの強さは変わっていません。</p>"
    return (
        '<!doctype html><html lang="ja"><meta charset="utf-8"><title>文の直し — 前と後</title><style>'
        "body{font:16px/1.7 sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;color:#222;background:#fff}"
        "table{width:100%;border-collapse:collapse;table-layout:fixed}td,th{border:1px solid #bbb;padding:8px;vertical-align:top;text-align:left}"
        "del{background:#fbd5d5}ins{background:#cdeccd;text-decoration:underline}</style>"
        f"<h1>文の直し — 前と後</h1>{warn}<table><tr><th>前（消した所は取り消し線）</th><th>後（足した所は下線）</th></tr>{''.join(rows)}</table></html>\n"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="文を直す前と後を比べる")
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("-o", "--output", help="違いに色を付けた HTML の出力先")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    before, after = read_lines(args.before), read_lines(args.after)
    found = changes(before, after)
    if args.output:
        Path(args.output).write_text(render(before, after, found), encoding="utf-8")
    for kind, word, x, y in found:
        print(f"{kind}「{word}」: {x} → {y}")
    print(f"疑い {len(found)} 件" if found else "数字と言い切りの強さは変わっていません")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
