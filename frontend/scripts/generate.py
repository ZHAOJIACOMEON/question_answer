#!/usr/bin/env python3
"""
从 questions.json 统一数据源生成/同步：
  1. 缺失的 HTML 模板
  2. question.md
  3. 数据库卡片（通过后端 API）

用法:
  python generate.py              # 只生成 HTML + question.md
  python generate.py --sync-db    # 同时同步到数据库
  python generate.py --next 36    # 在最大编号后追加一道新题
"""

import argparse
import json
import re
import sys
from pathlib import Path

QUESTION_DIR = Path(__file__).resolve().parent.parent / "question"
QUESTION_MD = QUESTION_DIR / "question.md"
QUESTIONS_JSON = QUESTION_DIR / "questions.json"

# 公共读写/生成逻辑复用 qcommon，保证题号口径与 reorder.py 一致（题号 = 数组位置）。
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qcommon as q  # noqa: E402


def generate_question_md(questions):
    """从 questions.json 重新生成 question.md，题号 = 数组位置（1 基）。"""
    q.regenerate_md(questions)

HTML_TEMPLATE = '''\
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  /* 所有颜色都是具体值,不依赖任何外部主题,复制即用 */
  :root {{
    --bg:#f6f6f3; --card:#ffffff;
    --ink:#1f1f1c; --ink-2:#6b6b64; --ink-3:#9b9b92;
    --line:#e6e5df;
  }}
  *{{box-sizing:border-box}}
  body{{
    margin:0; padding:24px; color:var(--ink);
    font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;
    line-height:1.6;
  }}
  main{{max-width:760px;margin:0 auto}}
</style>
</head>
<body>
<main>
  <!-- 在此编写答案内容，支持 SVG / 图片 / 交互组件 -->
  <p>待补充：{title}</p>
</main>
</body>
<''' + '''/html>
'''


def load_json():
    if not QUESTIONS_JSON.exists():
        sys.exit(f"找不到 {QUESTIONS_JSON}，请先创建或使用 new-question.py 初始化")
    return json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))


def generate_html(questions):
    """为缺失 HTML 的题目生成模板"""
    created = []
    for q in questions:
        ref = f"{q['id']:02d}"
        html_path = QUESTION_DIR / f"{ref}.html"
        if not html_path.exists():
            html_path.write_text(
                HTML_TEMPLATE.format(title=q["title"]), encoding="utf-8"
            )
            created.append(ref)
    return created


def generate_question_md(questions):
    """从 questions.json 重新生成 question.md"""
    lines = [
        "答案展示规则：",
        "1. 展示 iframe 字段对应的 html 页面；",
        "",
    ]
    for q in questions:
        lines.append(f"{q['id']}. {q['title']}")
    QUESTION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def sync_to_db():
    """调用后端 API 同步 question.md 到数据库"""
    try:
        import urllib.request
        import urllib.error
    except ImportError:
        print("⚠ 无法导入 urllib，请手动在页面点击「从 question.md 同步」")
        return

    # 尝试连接后端
    bases = [
        "http://127.0.0.1:8123",
        "http://127.0.0.1:18123",
    ]
    for base in bases:
        try:
            req = urllib.request.Request(
                f"{base}/api/sync", method="POST"
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                result = json.loads(resp.read())
                print(f"✓ 已同步到数据库: 新增 {result['added']}, "
                      f"更新 {result['updated']}, 跳过 {result['skipped']}, "
                      f"共 {result['total']} 张卡片")
                return
        except (urllib.error.URLError, OSError):
            continue
    print("⚠ 无法连接后端，请手动在页面点击「从 question.md 同步」")


def add_new(title, tags, questions):
    """追加一道新题到 questions.json"""
    next_id = max(q["id"] for q in questions) + 1
    new_q = {
        "id": next_id,
        "title": title,
        "tags": [t.strip() for t in tags.split(",") if t.strip()],
        "status": "pending",
    }
    questions.append(new_q)
    QUESTIONS_JSON.write_text(
        json.dumps(questions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"✓ 已追加到 questions.json: {next_id}. {title}")
    return next_id


def main():
    parser = argparse.ArgumentParser(description="从 questions.json 生成/同步题目")
    parser.add_argument("--sync-db", action="store_true", help="同步到数据库")
    parser.add_argument("--next", type=int, help="在指定编号后追加新题")
    parser.add_argument("--next-title", default="", help="新题标题（配合 --next 使用）")
    parser.add_argument("--next-tags", default="", help="新题标签（配合 --next 使用）")
    args = parser.parse_args()

    questions = load_json()

    # 追加新题模式
    if args.next is not None and args.next_title:
        idx = next(i for i, q in enumerate(questions) if q["id"] == args.next)
        new_id = args.next + 1
        # 如果 next 不是最大编号，需要插入到正确位置
        if new_id <= max(q["id"] for q in questions):
            # 找插入位置
            insert_pos = len(questions)
            for i, q in enumerate(questions):
                if q["id"] > new_id:
                    insert_pos = i
                    break
            new_q = {
                "id": new_id,
                "title": args.next_title,
                "tags": [t.strip() for t in args.next_tags.split(",") if t.strip()],
                "status": "pending",
            }
            questions.insert(insert_pos, new_q)
        else:
            new_q = {
                "id": new_id,
                "title": args.next_title,
                "tags": [t.strip() for t in args.next_tags.split(",") if t.strip()],
                "status": "pending",
            }
            questions.append(new_q)
        QUESTIONS_JSON.write_text(
            json.dumps(questions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"✓ 已追加: {new_id}. {args.next_title}")
        questions = load_json()

    # 1. 生成缺失的 HTML
    created = generate_html(questions)
    if created:
        print(f"✓ 已生成 {len(created)} 个 HTML 模板: {', '.join(created)}")
    else:
        print("✓ HTML 文件齐全，无需生成")

    # 2. 重新生成 question.md
    generate_question_md(questions)
    print(f"✓ 已生成 question.md（{len(questions)} 道题）")

    # 3. 可选：同步到数据库
    if args.sync_db:
        sync_to_db()

    # 统计
    done = sum(1 for q in questions if q.get("status") == "done")
    pending = len(questions) - done
    print(f"\n📊 共 {len(questions)} 题：已完成 {done}，待完成 {pending}")


if __name__ == "__main__":
    main()
