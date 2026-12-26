"""bookshelf.sh のテスト（標準ライブラリの unittest だけで動かす）。

フックをサブプロセスとして起動し、本番と同じく環境変数の置き場 → 標準出力の文脈で確かめる。
一覧ページの取得は、PATH の先頭に置いた偽の curl に答えさせる（ネットワークは使わない）。
"""

import os
import shutil
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "bookshelf.sh")

PAGE = """<!doctype html><html><body><h1>一覧</h1><ul>
<li class="note"><h2><a href="https://example.com/a" target="_blank">架空の記事A &amp; B</a></h2><p>要約</p></li>
<li class="note"><h2><a href="https://example.com/c">架空の記事C</a></h2></li>
</ul></body></html>"""


class BookshelfTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def note(self, name, category="tech"):
        with open(os.path.join(self.tmp, name), "w", encoding="utf-8") as f:
            f.write(f"---\ntitle: t\ncategory: {category}\n---\n\n本文\n")

    def fake_curl(self, body, code=0):
        path = os.path.join(self.tmp, "curl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"#!/bin/sh\ncat <<'HTML'\n{body}\nHTML\nexit {code}\n")
        os.chmod(path, 0o755)

    def run_hook(self, source):
        env = dict(os.environ, CLAUDE_PLUGIN_OPTION_SOURCE=source, PATH=self.tmp + os.pathsep + os.environ["PATH"])
        done = subprocess.run(["bash", HOOK], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0)
        return done.stdout

    def titles(self, out):
        return [line[2:] for line in out.split("\n\n", 1)[1].splitlines()]

    def test_folder_lists_newest_first_without_personal(self):
        self.note("2026-01-01-架空の古い記事.md")
        self.note("2026-02-01-架空の 新しい記事.md")
        self.note("2026-03-01-架空の私用の記事.md", category="personal")
        out = self.run_hook(self.tmp)
        self.assertEqual(self.titles(out), ["2026-02-01-架空の 新しい記事", "2026-01-01-架空の古い記事"])
        self.assertIn(f"{self.tmp} にある同じ名前の .md を読み", out)

    def test_output_stays_under_the_hook_limit(self):
        for i in range(300):
            self.note(f"2026-01-01-{i:03d}-{'長い題名' * 9}.md")
        out = self.run_hook(self.tmp)
        self.assertEqual(self.titles(out)[0][:14], "2026-01-01-299")
        self.assertLess(len(out), 10000)

    def test_list_page(self):
        self.fake_curl(PAGE)
        out = self.run_hook("https://example.com/")
        self.assertEqual(self.titles(out), ["架空の記事A &amp; B", "架空の記事C"])

    def test_silent_when_there_is_nothing_to_show(self):
        self.fake_curl("<html><body><h1>ログイン</h1></body></html>")
        for source in ("", os.path.join(self.tmp, "無い"), self.tmp, "https://example.com/", "http://example.com/"):
            with self.subTest(source=source):
                self.assertEqual(self.run_hook(source), "")


if __name__ == "__main__":
    unittest.main()
