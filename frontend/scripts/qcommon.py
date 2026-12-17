#!/usr/bin/env python3
"""题目文件的公共读写/生成逻辑，供 new-question.py / generate.py / reorder.py 共用。

数据模型（重要）
----------------
questions.json 是题目清单的唯一数据源。每道题：

  {
    "id": 3,               # 稳定内部编号：= question/NN.html 文件名，也是数据库卡片的身份。
                           # 永不重新分配，所有数据记录（答题流水、题库归类、掌握状态）都挂在它上面。
    "title": "...",
    "tags": ["..."],
    "status": "pending" | "done"
  }

「题号」不存进 json，而是等于该题在数组里的位置（第几个就是几号）。
这样随意插入 / 移动 / 删除题目时，题号会自动重排，而 id、html 文件名、数据库记录都不动。
"""

import json
import re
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


def html_ref(qid):
    """稳定 id -> html 文件名引用，如 3 -> '03'。"""
    return f"{qid:02d}"


def html_path(qid):
    return QUESTION_DIR / f"{html_ref(qid)}.html"


def load_questions():
    """读取 questions.json。不存在或为空列表时报错退出。"""
    if not QUESTIONS_JSON.exists():
        raise SystemExit(f"找不到 {QUESTIONS_JSON}，请先用 new-question.py 初始化")
    data = json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("questions.json 格式错误：顶层应是数组")
    return data


def save_questions(data):
    QUESTIONS_JSON.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def fresh_id(data):
    """取一个绝不与现有 id 冲突的新稳定 id（max + 1）。"""
    return (max((q["id"] for q in data), default=0)) + 1


def regenerate_md(data):
    """根据 questions.json 重新生成 question.md。

    题号 = 数组位置（1 基）。行的开头数字是给人看的题号，html 文件名仍按稳定 id。
    """
    lines = [
        "答案展示规则：",
        "1. 展示 iframe 字段对应的 html 页面；",
        "",
    ]
    for i, q in enumerate(data):
        lines.append(f"{i + 1}. {q['title']}")
    QUESTION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ensure_html(data):
    """为缺失 html 的题生成模板（按稳定 id 命名）。返回新建的引用列表。"""
    created = []
    for q in data:
        path = html_path(q["id"])
        if not path.exists():
            path.write_text(HTML_TEMPLATE.format(title=q["title"]), encoding="utf-8")
            created.append(html_ref(q["id"]))
    return created


def sync_db():
    """尝试通过后端 API 同步到数据库；连不上则返回提示。"""
    import urllib.error
    import urllib.request

    bases = ["http://127.0.0.1:8123", "http://127.0.0.1:18123"]
    for base in bases:
        try:
            req = urllib.request.Request(f"{base}/api/sync", method="POST")
            with urllib.request.urlopen(req, timeout=3) as resp:
                result = json.loads(resp.read())
                print(
                    f"✓ 已同步到数据库: 新增 {result['added']}, "
                    f"更新 {result['updated']}, 跳过 {result['skipped']}, "
                    f"共 {result['total']} 张卡片"
                )
                return True
        except (urllib.error.URLError, OSError):
            continue
    return False


def finalize(data, create_html=True, sync=False):
    """保存 json、重生成 md、（可选）生成 html、（可选）同步数据库。返回新建的 html 引用。"""
    save_questions(data)
    regenerate_md(data)
    created = ensure_html(data) if create_html else []
    if created:
        print(f"✓ 已生成 {len(created)} 个 HTML 模板: {', '.join(created)}")
    if sync:
        if not sync_db():
            print("⚠ 无法连接后端，稍后在页面点「从 question.md 同步」或运行 "
                  "`python backend/sync_questions.py`")
    return created
