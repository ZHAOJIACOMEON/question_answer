"""从 frontend/question/questions.json 同步固定题目到数据库。

questions.json 是题目清单的唯一数据源。每道题的稳定 id 对应 question/NN.html，
并作为卡片的 answer_ref（身份，所有数据记录挂在它上面）；前台题号等于它在数组里的
位置，写入 question_no。这样随意调整题目顺序只改 question_no，id、html、已加入的
题库归类都不受影响。

用法：
    python3 backend/sync_questions.py

规则：
- 只有存在对应 NN.html 的题目才会写入，缺失的会跳过并提示。
- 不在 questions.json 中的旧 component 卡片（含历史示例卡）会被删除；
  仍存在的编号会更新题目文字与题号，并保留其题库归类。
"""
import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "cards.db"
QUESTION_DIR = BASE_DIR.parent / "frontend" / "question"
JSON_PATH = QUESTION_DIR / "questions.json"


def ensure_question_no_column(cursor):
    """老数据库可能没有 question_no 列，补上。"""
    cols = {row[1] for row in cursor.execute("PRAGMA table_info(cards)").fetchall()}
    if "question_no" not in cols:
        cursor.execute("ALTER TABLE cards ADD COLUMN question_no INTEGER NOT NULL DEFAULT 0")


def load_items():
    """返回 [(ref, question, question_no), ...]，仅包含存在对应 NN.html 的题目。"""
    if not JSON_PATH.is_file():
        raise SystemExit(f"找不到题目数据源：{JSON_PATH}")
    try:
        data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"questions.json 解析失败: {exc}")

    items = []
    for pos, q in enumerate(data, start=1):
        ref = f"{int(q['id']):02d}"
        question = (q.get("title") or "").strip()
        if not (QUESTION_DIR / f"{ref}.html").is_file():
            print(f"  跳过 {ref}（缺少 {ref}.html）：{question}")
            continue
        items.append((ref, question, pos))
    return items


def main():
    items = load_items()
    if not items:
        raise SystemExit("没有解析到任何题目（需要 id 且存在对应 NN.html）")

    refs = [ref for ref, _, _ in items]
    placeholders = ",".join("?" * len(refs))

    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 8000")
    cursor = conn.cursor()

    ensure_question_no_column(cursor)

    # 删除非固定题（历史示例卡）以及不在数据源中的固定题；保留仍存在的题库归类。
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
    for ref, question, question_no in items:
        existing = cursor.execute(
            "SELECT id FROM cards WHERE answer_type='component' AND answer_ref=?", (ref,)
        ).fetchone()
        if existing:
            cursor.execute(
                "UPDATE cards SET question=?, question_no=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (question, question_no, existing["id"]),
            )
            updated += 1
        else:
            cursor.execute(
                "INSERT INTO cards (question, answer, answer_type, answer_ref, question_no, note) "
                "VALUES (?,?,?,?,?,?)",
                (question, "", "component", ref, question_no, ""),
            )
            added += 1

    conn.commit()
    total = cursor.execute("SELECT COUNT(*) n FROM cards").fetchone()["n"]
    conn.close()
    print(f"同步完成：新增 {added}，更新 {updated}，删除 {stale}，当前共 {total} 条。")


if __name__ == "__main__":
    main()
