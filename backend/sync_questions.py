"""从 frontend/question/question.md 同步固定题目到数据库。

question.md 是题目清单的唯一数据源：每条带编号的题目（如 `1. 线性关系如何理解？`）
会对应 question/01.html。运行本脚本后，数据库里的卡片与 md 完全一致。

用法：
    python3 backend/sync_questions.py

规则：
- 编号后需有点号 + 空格（如 `1. `），否则会忽略（可写说明文字）。
- 只有存在对应 NN.html 的题目才会写入，缺失的会跳过并提示。
- 不在 md 中的旧卡片（含历史示例卡）会被删除；仍存在的编号会更新题目文字并保留其题库归类。
"""
import re
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "cards.db"
QUESTION_DIR = BASE_DIR.parent / "frontend" / "question"
MD_PATH = QUESTION_DIR / "question.md"


def parse_questions(md_text):
    """返回 [(ref, question), ...]，仅包含存在对应 NN.html 的题目。"""
    pattern = re.compile(r"^\s*(\d+)\.\s+(\S.*?)\s*$")
    items = []
    for line in md_text.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        ref = f"{int(match.group(1)):02d}"
        question = match.group(2).strip()
        if not (QUESTION_DIR / f"{ref}.html").is_file():
            print(f"  跳过 {ref}（缺少 {ref}.html）：{question}")
            continue
        items.append((ref, question))
    return items


def main():
    if not MD_PATH.is_file():
        raise SystemExit(f"找不到题目清单：{MD_PATH}")
    items = parse_questions(MD_PATH.read_text(encoding="utf-8"))
    if not items:
        raise SystemExit("没有解析到任何题目（需要编号且存在对应 NN.html）")

    refs = [ref for ref, _ in items]
    placeholders = ",".join("?" * len(refs))

    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 8000")
    cursor = conn.cursor()

    # 删除非固定题（历史示例卡）以及不在 md 中的固定题；保留仍存在的题库归类。
    stale = cursor.execute(
        f"SELECT COUNT(*) n FROM cards "
        f"WHERE answer_type != 'component' OR answer_ref NOT IN ({placeholders})",
        refs,
    ).fetchone()["n"]
    cursor.execute(
        f"DELETE FROM cards "
        f"WHERE answer_type != 'component' OR answer_ref NOT IN ({placeholders})",
        refs,
    )

    added = updated = 0
    for ref, question in items:
        existing = cursor.execute(
            "SELECT id FROM cards WHERE answer_type='component' AND answer_ref=?", (ref,)
        ).fetchone()
        if existing:
            cursor.execute(
                "UPDATE cards SET question=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (question, existing["id"]),
            )
            updated += 1
        else:
            cursor.execute(
                "INSERT INTO cards (question, answer, answer_type, answer_ref, note) VALUES (?,?,?,?,?)",
                (question, "", "component", ref, ""),
            )
            added += 1

    conn.commit()
    total = cursor.execute("SELECT COUNT(*) n FROM cards").fetchone()["n"]
    conn.close()
    print(f"同步完成：新增 {added}，更新 {updated}，删除 {stale}，当前共 {total} 条。")


if __name__ == "__main__":
    main()
