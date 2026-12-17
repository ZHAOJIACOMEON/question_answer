#!/usr/bin/env python3
"""
新建 / 重命名题目：一步到位处理 HTML + question.md + questions.json。

用法:
  # 新建题目（标题在前、编号在后）
  python new-question.py "题目标题" 36
  python new-question.py --next "题目标题"
  python new-question.py "题目标题" 36 --tags "基础概念,数学"

  # 重命名（修改编号时自动移动 HTML 文件）
  python new-question.py --rename 36 37 --title "新标题"

  # 强制覆盖已有 HTML
  python new-question.py 36 "题目标题" --force
"""

import argparse
import json
import re
import sys
from pathlib import Path

QUESTION_DIR = Path(__file__).resolve().parent.parent / "question"
QUESTION_MD = QUESTION_DIR / "question.md"
QUESTIONS_JSON = QUESTION_DIR / "questions.json"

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
</html>
'''


def parse_question_md(path: Path):
    """解析 question.md，返回 [(编号, 标题), ...]"""
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*(\d+)\.\s+(\S.*?)\s*$", line)
        if m:
            entries.append((int(m.group(1)), m.group(2).strip()))
    return entries


def find_next_id(entries):
    """取当前最大编号 + 1"""
    return max((num for num, _ in entries), default=0) + 1


def get_tags_from_json():
    """从 questions.json 读取已有标签"""
    if not QUESTIONS_JSON.exists():
        return []
    data = json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))
    all_tags = set()
    for q in data:
        for t in q.get("tags", []):
            all_tags.add(t)
    return sorted(all_tags)


def rename_question(old_id, new_id, new_title=None):
    """重命名题目：移动 HTML、更新 question.md、更新 questions.json。"""
    data = []
    if QUESTIONS_JSON.exists():
        data = json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))

    # 找旧题
    old_q = None
    for q in data:
        if q["id"] == old_id:
            old_q = q
            break
    if not old_q:
        sys.exit(f"questions.json 中找不到编号 {old_id}")

    # 确定新标题
    title = new_title or old_q["title"]

    # 1. 移动 HTML 文件
    old_ref = f"{old_id:02d}"
    new_ref = f"{new_id:02d}"
    old_html = QUESTION_DIR / f"{old_ref}.html"
    new_html = QUESTION_DIR / f"{new_ref}.html"

    if not old_html.is_file():
        print(f"⚠ {old_ref}.html 不存在，将创建新文件")
    elif new_html.exists():
        sys.exit(f"⚠ {new_ref}.html 已存在，请手动删除或使用 --force")

    if old_html.is_file():
        # 如果新文件不存在，直接重命名
        if not new_html.exists():
            old_html.rename(new_html)
            print(f"✓ 已重命名 {old_ref}.html → {new_ref}.html")
        else:
            print(f"⚠ {new_ref}.html 已存在，跳过文件重命名")

    # 2. 更新 questions.json
    for q in data:
        if q["id"] == old_id:
            q["id"] = new_id
            q["title"] = title
            break
    QUESTIONS_JSON.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"✓ 已更新 questions.json: {old_id} → {new_id}")

    # 3. 重新生成 question.md
    lines = [
        "答案展示规则：",
        "1. 展示 iframe 字段对应的 html 页面；",
        "",
    ]
    # 排序：先按数字大小
    for q in sorted(data, key=lambda x: x["id"]):
        lines.append(f"{q['id']}. {q['title']}")
    QUESTION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"✓ 已重新生成 question.md")

    print(f"\n完成！{old_id} → {new_id}: {title}")


def main():
    parser = argparse.ArgumentParser(description="新建/重命名题目")
    parser.add_argument("title", nargs="?", help="题目标题")
    parser.add_argument("id", nargs="?", type=int, help="题目编号")
    parser.add_argument("--tags", default="", help='标签，逗号分隔，如 "基础概念,数学"')
    parser.add_argument("--next", action="store_true", help="自动取下一编号")
    parser.add_argument("--force", action="store_true", help="覆盖已有 HTML 文件")
    parser.add_argument("--rename", nargs=2, type=int, metavar=("OLD", "NEW"),
                        help="重命名题目编号")
    parser.add_argument("--title", dest="title_override", help="重命名时覆盖标题")
    args = parser.parse_args()

    if not QUESTION_MD.is_file():
        sys.exit(f"找不到 {QUESTION_MD}")

    # 重命名模式
    if args.rename:
        old_id, new_id = args.rename
        if old_id == new_id:
            sys.exit("新旧编号相同，无需重命名")
        rename_question(old_id, new_id, args.title_override)
        return

    entries = parse_question_md(QUESTION_MD)
    existing_ids = {num for num, _ in entries}

    # 确定编号
    if args.next or args.id is None:
        new_id = find_next_id(entries)
        print(f"自动编号 → {new_id}")
    else:
        new_id = args.id
        if new_id in existing_ids:
            print(f"⚠ 编号 {new_id} 已存在（{dict(entries)[new_id]}）")

    # 确定标题
    if not args.title:
        sys.exit("请提供题目标题")
    title = args.title.strip()

    # 检查 HTML 文件
    ref = f"{new_id:02d}"
    html_path = QUESTION_DIR / f"{ref}.html"
    if html_path.exists() and not args.force:
        print(f"⚠ {ref}.html 已存在，未覆盖（加 --force 可强制覆盖）")
    else:
        html_content = HTML_TEMPLATE.format(title=title)
        html_path.write_text(html_content, encoding="utf-8")
        print(f"✓ 已创建 {ref}.html")

    # 追加到 question.md
    entry_line = f"{new_id}. {title}"
    lines = QUESTION_MD.read_text(encoding="utf-8").splitlines()
    # 去掉尾部空行
    while lines and not lines[-1].strip():
        lines.pop()

    # 检查是否已存在该编号
    already = any(re.match(rf"^\s*{new_id}\.\s+\S", l) for l in lines)
    if already and not args.force:
        print(f"⚠ question.md 中已有编号 {new_id}，未重复写入")
    else:
        lines.append(entry_line)
        QUESTION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"✓ 已追加到 question.md: {entry_line}")

    # 更新 questions.json（如果存在）
    if QUESTIONS_JSON.exists():
        data = json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        # 已存在则更新
        found = False
        for q in data:
            if q["id"] == new_id:
                q["title"] = title
                if tags:
                    q["tags"] = tags
                found = True
                break
        if not found:
            data.append({"id": new_id, "title": title, "tags": tags, "status": "pending"})
        QUESTIONS_JSON.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"✓ 已更新 questions.json")

    # 显示可用标签供参考
    tags_list = get_tags_from_json()
    if tags_list:
        print(f"\n💡 已有标签: {', '.join(tags_list)}")

    print(f"\n下一步：编辑 question/{ref}.html 填充内容，然后运行：")
    print(f"  python scripts/generate.py   # 同步到数据库")
    print(f"  或在页面点击「从 question.md 同步」")


if __name__ == "__main__":
    main()
