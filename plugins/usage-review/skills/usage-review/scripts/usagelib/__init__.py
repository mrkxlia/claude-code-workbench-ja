"""analyze_sessions.py の中身。

ログの読み方はエージェントごとに違うので claude.py・codex.py に分け、どちらも model.py の共通の形
（Usage・ToolCall・Session）に直して返す。数え方は aggregate.py、改善候補の閾値と規則は rules.py、
出力の形は report.py が持つ。
"""
