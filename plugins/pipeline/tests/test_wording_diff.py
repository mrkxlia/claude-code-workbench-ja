import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/task-pipeline/scripts"))
import wording_diff as w  # noqa: E402


class WordingDiffTest(unittest.TestCase):
    def test_same_meaning_has_no_findings(self):
        before = ["適切に対応し、月15,000円で様々な備品を管理します"]
        after = ["月15000円で、ノートPCと工具を管理します"]
        self.assertEqual(w.changes(before, after), [])

    def test_number_and_strength_changes_are_found(self):
        found = w.changes(["15時までに必ず確認する。減る見込み"], ["16時までに確認する。減る"])
        self.assertEqual({(k, x) for k, x, _, _ in found},
                         {("数字", "15時"), ("数字", "16時"), ("言い切りの強さ", "必ず"), ("言い切りの強さ", "見込み")})

    def test_html_is_read_as_text_and_diff_is_escaped(self):
        with tempfile.TemporaryDirectory() as d:
            a, b, out = (Path(d) / n for n in ("a.html", "b.html", "o.html"))
            a.write_text("<style>p{width:99px}</style><p>様々な物を 3件 直す</p><p>同じ</p>", encoding="utf-8")
            b.write_text("<p>&lt;台帳&gt;を 3件 直す</p><p>同じ</p>", encoding="utf-8")
            self.assertEqual(w.main([str(a), str(b), "-o", str(out)]), 0)
            page = out.read_text(encoding="utf-8")
            self.assertIn("&lt;", page)
            self.assertNotIn("<台帳>", page)
            self.assertNotIn("同じ", page)

    def test_wide_digits_match_but_circled_numbers_stay(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.txt"
            path.write_text("①は１５，０００円", encoding="utf-8")
            self.assertEqual(w.read_lines(path), ["①は15,000円"])

    def test_removed_line_does_not_shift_pairs(self):
        pairs = list(w._pairs(["消す行です", "台帳を適切に確認する"], ["台帳を毎朝確認する"]))
        self.assertEqual(pairs, [("消す行です", ""), ("台帳を適切に確認する", "台帳を毎朝確認する")])


if __name__ == "__main__":
    unittest.main()
