from __future__ import annotations
"""统一的题目渲染（C-028）。

真实场景发现：C-Eval / MMLU-Pro 的选项存在 questions.jsonl 的 choices 字段，
而 prompt 只发了题干 -> 模型看不到选项，只能随口作答，
选择题抽取失败率 63%。此模块统一渲染。
"""
LETTERS = "ABCDEFGHIJ"


def render_question(row: dict, with_options: bool = True) -> str:
    q = (row.get("question") or "").strip()
    ch = row.get("choices")
    if not with_options or not ch:
        return q
    lines = [q, "", "选项："]
    for i, c in enumerate(ch):
        if i >= len(LETTERS):
            break
        lines.append(f"{LETTERS[i]}. {c}")
    lines.append("")
    lines.append("只回答选项字母，不要输出选项内容。")
    return "\n".join(lines)


def render_baseline(row: dict) -> str:
    """E1/E2 基线用的渲染（同一题面，不加人格）。"""
    return render_question(row)
