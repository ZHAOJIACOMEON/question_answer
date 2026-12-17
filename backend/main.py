"""记忆卡片后端：FastAPI + SQLite（本地数据库）"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import sqlite3
import json
from pathlib import Path
from typing import Optional
import re

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "cards.db"
FRONTEND_DIR = BASE_DIR.parent / "frontend"

app = FastAPI(title="记忆卡片 API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS decks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        slug TEXT NOT NULL UNIQUE,
        description TEXT DEFAULT '',
        icon TEXT DEFAULT '📚',
        is_all INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        answer_type TEXT NOT NULL DEFAULT 'text',
        answer_ref TEXT DEFAULT '',
        note TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS card_decks (
        card_id INTEGER NOT NULL,
        deck_id INTEGER NOT NULL,
        added_at TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (card_id, deck_id),
        FOREIGN KEY (card_id) REFERENCES cards(id) ON DELETE CASCADE,
        FOREIGN KEY (deck_id) REFERENCES decks(id) ON DELETE CASCADE
    );
    -- 答题流水：每条 = 一条训练样本。刻意不设外键，删卡不删样本。
    CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        card_id INTEGER NOT NULL,
        result INTEGER NOT NULL,        -- 1=会, 0=不会
        tick_at INTEGER NOT NULL,       -- 答题时的全局 tick
        x_gap INTEGER NOT NULL,         -- 答题前：距上次复习过了几次答题
        x_accuracy REAL NOT NULL,       -- 答题前：历史答对率
        x_streak INTEGER NOT NULL,      -- 答题前：连续答对次数
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_reviews_card ON reviews(card_id);
    -- 每张卡的调度状态（当前值，会被覆盖更新）
    CREATE TABLE IF NOT EXISTS card_state (
        card_id INTEGER PRIMARY KEY,   -- 无外键：删卡后状态留着，不牵连样本
        level INTEGER NOT NULL DEFAULT 1,
        due_tick INTEGER NOT NULL DEFAULT 0,
        streak INTEGER NOT NULL DEFAULT 0,
        reviews_count INTEGER NOT NULL DEFAULT 0
    );
    -- 全局刻度：按"答题次数"计时，不用日期
    CREATE TABLE IF NOT EXISTS meta (
        key TEXT PRIMARY KEY,
        value INTEGER NOT NULL
    );
    INSERT OR IGNORE INTO meta (key, value) VALUES ('tick', 0);
    """)
    # Add answer-component fields to existing databases without rewriting old card records.
    columns = {row[1] for row in c.execute("PRAGMA table_info(cards)").fetchall()}
    if "answer_type" not in columns:
        c.execute("ALTER TABLE cards ADD COLUMN answer_type TEXT NOT NULL DEFAULT 'text'")
    if "answer_ref" not in columns:
        c.execute("ALTER TABLE cards ADD COLUMN answer_ref TEXT DEFAULT ''")
    # 前台展示题号：与稳定 id（answer_ref）解耦，等于题目在 questions.json 里的位置，可随时调整。
    if "question_no" not in columns:
        c.execute("ALTER TABLE cards ADD COLUMN question_no INTEGER NOT NULL DEFAULT 0")
    conn.commit()
    # 内置题库（all 为虚拟「全部题库」，不真正存关联）
    for name, slug, desc, icon, is_all in [
        ("全部题库", "all", "所有卡片", "🗂️", 1),
        ("疑难点", "difficult", "容易卡壳、需要反复过的题", "⚠️", 0),
        ("高频面试", "interview", "面试常考、需要脱口而出的题", "🎯", 0),
        ("易掌握", "easy", "已经掌握、用来巩固复习的题", "✅", 0),
    ]:
        c.execute(
            "INSERT OR IGNORE INTO decks (name, slug, description, icon, is_all) VALUES (?,?,?,?,?)",
            (name, slug, desc, icon, is_all),
        )
    # 示例题目（仅首次初始化时写入，用户可自行在页面增删改）
    if c.execute("SELECT COUNT(*) n FROM cards").fetchone()["n"] == 0:
        samples = [
            ("sklearn 建模的六个步骤是什么？",
             "导包 → 拆分数据 → 预处理 → 建模 → 训练 → 评估\n（导 · 拆 · 预 · 建 · 训 · 评）",
             "口诀：导拆预建训评。所有算法都是这六幕，只有导包路径和模型类名在换。"),
            ("什么是过拟合和欠拟合？",
             "过拟合：模型把训练集背得太熟，换批数据就懵（死记硬背真题）。\n欠拟合：模型太简单，连训练集都没学好（书都没看完）。",
             "画面：过拟合=背答案的学生，欠拟合=没复习的学生。"),
            ("归一化与标准化的公式和区别？",
             "归一化：x' = (x - min) / (max - min)，压缩到 [0,1]。\n标准化：x' = (x - μ) / σ，均值为0、方差为1。",
             "归一化=把身高压进 0~1 米尺子；标准化=看离平均分几个标准差。"),
            ("精确率、召回率、F1 怎么计算？",
             "精确率 = TP / (TP + FP)，别冤枉好人。\n召回率 = TP / (TP + FN)，别漏掉小偷。\nF1 = 2PR / (P + R)，两头都顾。",
             "给 TP/FP/FN/TN 各一张脸：抓对/冤枉/漏掉/放对。"),
            ("KNN 分类和回归的区别？",
             "分类：看最近的 k 个邻居，少数服从多数，输出类别。\n回归：看最近的 k 个邻居，取平均值，输出数值。",
             "一句人话：分类看邻居投票，回归看邻居平均。"),
            ("随机森林为什么比单棵树稳定？",
             "多棵树各自学习，分类时加权投票、回归时取平均，抵消单棵树的偏差和噪声，鲁棒性更强。",
             "画面：一群专家开会投票，比一个人拍脑袋靠谱。"),
            ("交叉验证网格搜索在做什么？",
             "param_grid 列出候选参数，cv=5 表示每个参数考 5 场（5 折），取平均分，选最高的作为 best_params_。",
             "画面：4 个选手各考 5 场，取平均分选冠军。"),
        ]
        for q, a, note in samples:
            c.execute("INSERT INTO cards (question, answer, note) VALUES (?,?,?)", (q, a, note))
        conn.commit()
    conn.close()


init_db()


# ---------- 数据模型 ----------
class CardIn(BaseModel):
    question: str
    answer: str = ""
    answer_type: str = "text"
    answer_ref: str = ""
    note: Optional[str] = ""


def validate_card_answer(card: CardIn):
    if card.answer_type == "text":
        if not card.answer.strip():
            raise HTTPException(400, "文本答案不能为空")
        return
    if card.answer_type != "component":
        raise HTTPException(400, "答案类型不支持")
    if not re.fullmatch(r"\d{2,}", card.answer_ref or ""):
        raise HTTPException(400, "组件编号需为数字，例如 01")
    component_path = FRONTEND_DIR / "question" / f"{card.answer_ref}.html"
    if not component_path.is_file():
        raise HTTPException(404, f"答案组件 {card.answer_ref}.html 不存在")


# ---------- 复习 / 样本：数据模型与特征计算 ----------
class ReviewIn(BaseModel):
    card_id: int
    result: int                      # 1=会, 0=不会

# 各关卡答对后，距下次出场要经历的答题次数
LEVEL_INTERVALS = {1: 10, 2: 1, 3: 3, 4: 7}   # L1 冷却 10 场，避免答错的题下一场就被抽回来霸屏


def get_tick(conn):
    """全局答题计数器：已完成多少次答题（按次数计时，不用日期）。"""
    row = conn.execute("SELECT value FROM meta WHERE key='tick'").fetchone()
    return row["value"] if row else 0


def calc_x(conn, card_id):
    """答题前算三个输入特征。铁律：只用历史，绝不掺入本次结果，否则数据泄漏。"""
    state = conn.execute(
        "SELECT streak FROM card_state WHERE card_id=?", (card_id,)
    ).fetchone()
    streak = state["streak"] if state else 0
    hist = conn.execute(
        "SELECT result, tick_at FROM reviews WHERE card_id=? ORDER BY id", (card_id,)
    ).fetchall()
    if not hist:
        return 0, 0.5, 0                      # 冷启动默认值
    wins = sum(1 for r in hist if r["result"] == 1)
    accuracy = wins / len(hist)
    gap = get_tick(conn) - hist[-1]["tick_at"]
    return gap, accuracy, streak


# ---------- API ----------
@app.get("/api/decks")
def list_decks():
    """题库列表（动态，新增题库只需往 decks 表插一行）"""
    conn = get_conn()
    rows = conn.execute("""
        SELECT d.*, COUNT(cd.card_id) AS count
        FROM decks d LEFT JOIN card_decks cd ON d.id = cd.deck_id
        GROUP BY d.id ORDER BY d.id
    """).fetchall()
    total = conn.execute("SELECT COUNT(*) n FROM cards").fetchone()["n"]
    conn.close()
    result = []
    for r in rows:
        item = dict(r)
        if item["is_all"]:
            item["count"] = total
        result.append(item)
    return result


@app.get("/api/cards")
def list_cards(deck: str = "all"):
    conn = get_conn()
    if deck == "all":
        rows = conn.execute("SELECT * FROM cards ORDER BY id DESC").fetchall()
    else:
        rows = conn.execute("""
            SELECT c.* FROM cards c
            JOIN card_decks cd ON c.id = cd.card_id
            JOIN decks d ON d.id = cd.deck_id
            WHERE d.slug = ? ORDER BY c.id DESC
        """, (deck,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/cards/{card_id}/decks")
def card_decks(card_id: int):
    """某卡片当前所在题库的 slug 列表（用于按钮高亮）"""
    conn = get_conn()
    rows = conn.execute("""
        SELECT d.slug FROM decks d
        JOIN card_decks cd ON d.id = cd.deck_id
        WHERE cd.card_id = ?
    """, (card_id,)).fetchall()
    conn.close()
    return [r["slug"] for r in rows]


@app.post("/api/cards/{card_id}/toggle/{deck_slug}")
def toggle_deck(card_id: int, deck_slug: str):
    """流转：把卡片加入/移出某题库（toggle），返回加入状态"""
    conn = get_conn()
    deck = conn.execute("SELECT * FROM decks WHERE slug=? AND is_all=0", (deck_slug,)).fetchone()
    if not deck:
        conn.close()
        raise HTTPException(404, "题库不存在")
    if not conn.execute("SELECT 1 FROM cards WHERE id=?", (card_id,)).fetchone():
        conn.close()
        raise HTTPException(404, "卡片不存在")
    exists = conn.execute(
        "SELECT 1 FROM card_decks WHERE card_id=? AND deck_id=?", (card_id, deck["id"])
    ).fetchone()
    if exists:
        conn.execute("DELETE FROM card_decks WHERE card_id=? AND deck_id=?", (card_id, deck["id"]))
        added = False
    else:
        conn.execute("INSERT INTO card_decks (card_id, deck_id) VALUES (?,?)", (card_id, deck["id"]))
        added = True
    conn.commit()
    conn.close()
    return {"deck": deck_slug, "added": added}


QUESTION_MD = FRONTEND_DIR / "question" / "question.md"
QUESTIONS_JSON = FRONTEND_DIR / "question" / "questions.json"

# 新建题目时生成的 html 占位模板（与 frontend/scripts/qcommon.py 保持一致）。
HTML_TEMPLATE_Q = '''\
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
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


class QItem(BaseModel):
    """网页编辑器提交的一道题（顺序即前台题号）。"""
    id: int
    title: str = ""
    tags: list[str] = []
    status: str = "pending"
    is_new: bool = False          # 网页里新建的题目：由后端分配稳定 id 并生成 html


def _ref(qid: int) -> str:
    return f"{int(qid):02d}"


def _regenerate_question_md(items: list[dict]):
    """按 items 的数组顺序重写 question.md（题号 = 位置，1 基）。"""
    lines = [
        "答案展示规则：",
        "1. 展示 iframe 字段对应的 html 页面；",
        "",
    ]
    for i, item in enumerate(items, start=1):
        lines.append(f"{i}. {item.get('title', '')}")
    QUESTION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


@app.get("/api/questions")
def list_questions():
    """返回题目清单（网页编辑器用）。顺序即前台题号；html 标记表示答案页面是否存在。"""
    if not QUESTIONS_JSON.is_file():
        raise HTTPException(404, "questions.json 不存在")
    try:
        data = json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(400, f"questions.json 解析失败: {exc}")
    out = []
    for pos, item in enumerate(data, start=1):
        out.append({
            "id": int(item["id"]),
            "title": item.get("title", ""),
            "tags": item.get("tags", []),
            "status": item.get("status", "pending"),
            "no": pos,
            "html": (FRONTEND_DIR / "question" / f"{_ref(item['id'])}.html").is_file(),
        })
    return out


@app.post("/api/questions/save")
def save_questions(items: list[QItem]):
    """保存网页编辑器里的题目顺序 / 标题 / 标签 / 状态，重写 questions.json 与 question.md。

    - 已有 id：原地更新 title/tags/status，保持题目自带的稳定 id 不变。
    - is_new=True：分配一个新的稳定 id（max+1），并生成 html 占位模板。
    顺序严格按提交数组排列；前台题号 = 数组位置。
    """
    if not QUESTIONS_JSON.is_file():
        raise HTTPException(404, "questions.json 不存在")
    try:
        current = json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(400, f"questions.json 解析失败: {exc}")

    by_id = {int(q["id"]): q for q in current}
    next_id = max(by_id, default=0) + 1

    rebuilt = []
    created_html = []
    for it in items:
        if it.is_new:
            qid = next_id
            next_id += 1
            q = {"id": qid, "title": it.title.strip(),
                 "tags": [t.strip() for t in it.tags if t.strip()],
                 "status": it.status if it.status in ("pending", "done") else "pending"}
            html_path = FRONTEND_DIR / "question" / f"{_ref(qid)}.html"
            if not html_path.exists():
                html_path.write_text(HTML_TEMPLATE_Q.format(title=q["title"]), encoding="utf-8")
                created_html.append(_ref(qid))
        else:
            qid = int(it.id)
            if qid not in by_id:
                raise HTTPException(400, f"题目 {qid} 不存在")
            q = by_id[qid]                      # 保留其它字段
            q["title"] = it.title.strip()
            q["tags"] = [t.strip() for t in it.tags if t.strip()]
            q["status"] = it.status if it.status in ("pending", "done") else q.get("status", "pending")
        rebuilt.append(q)

    QUESTIONS_JSON.write_text(
        json.dumps(rebuilt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    _regenerate_question_md(rebuilt)
    return {"count": len(rebuilt), "created_html": created_html,
            "message": f"已保存 {len(rebuilt)} 题" + (f"，新建 html: {', '.join(created_html)}" if created_html else "")}


@app.post("/api/sync")
def sync_questions():
    """从 questions.json 同步固定题目到卡片库。

    questions.json 是题目清单的唯一数据源。每道题的稳定 id 对应 question/NN.html，
    并作为卡片的 answer_ref（身份）；前台题号等于它在数组里的位置，写入 question_no。
    这样随意调整题目顺序只改 question_no，id、html、已加入的题库归类都不受影响。
    """
    if not QUESTIONS_JSON.is_file():
        raise HTTPException(404, "questions.json 不存在")
    try:
        items = json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(400, f"questions.json 解析失败: {exc}")

    added = updated = skipped = 0
    conn = get_conn()
    c = conn.cursor()
    for pos, item in enumerate(items, start=1):
        ref = f"{int(item['id']):02d}"          # 稳定 id -> NN，html 文件名 + 卡片身份
        question = (item.get("title") or "").strip()
        question_no = pos                        # 前台题号 = 数组位置
        # 只有存在对应 NN.html 的题目才作为 component 卡片写入
        if not (FRONTEND_DIR / "question" / f"{ref}.html").is_file():
            skipped += 1
            continue
        existing = c.execute(
            "SELECT id FROM cards WHERE answer_type='component' AND answer_ref=?", (ref,)
        ).fetchone()
        if existing:
            c.execute(
                "UPDATE cards SET question=?, question_no=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (question, question_no, existing["id"]),
            )
            updated += 1
        else:
            c.execute(
                "INSERT INTO cards (question, answer, answer_type, answer_ref, question_no, note) "
                "VALUES (?,?,?,?,?,?)",
                (question, "", "component", ref, question_no, ""),
            )
            added += 1
    # 删除已不在 questions.json 中的旧 component 卡片（保留非 component 卡片与其题库归类）
    refs = [f"{int(item['id']):02d}" for item in items
            if (FRONTEND_DIR / "question" / f"{int(item['id']):02d}.html").is_file()]
    if refs:
        placeholders = ",".join("?" * len(refs))
        stale = c.execute(
            f"SELECT COUNT(*) n FROM cards WHERE answer_type='component' AND answer_ref NOT IN ({placeholders})",
            refs,
        ).fetchone()["n"]
        c.execute(
            f"DELETE FROM cards WHERE answer_type='component' AND answer_ref NOT IN ({placeholders})",
            refs,
        )
    else:
        stale = 0
    conn.commit()
    total = c.execute("SELECT COUNT(*) n FROM cards").fetchone()["n"]
    conn.close()
    return {"added": added, "updated": updated, "skipped": skipped,
            "removed": stale, "total": total}


@app.post("/api/cards")
def add_card(card: CardIn):
    validate_card_answer(card)
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO cards (question, answer, answer_type, answer_ref, note) VALUES (?,?,?,?,?)",
        (card.question, card.answer or "", card.answer_type, card.answer_ref or "", card.note or ""),
    )
    conn.commit()
    cid = cur.lastrowid
    conn.close()
    return {"id": cid, "message": "已添加"}


@app.put("/api/cards/{card_id}")
def update_card(card_id: int, card: CardIn):
    validate_card_answer(card)
    conn = get_conn()
    if not conn.execute("SELECT 1 FROM cards WHERE id=?", (card_id,)).fetchone():
        conn.close()
        raise HTTPException(404, "卡片不存在")
    conn.execute(
        "UPDATE cards SET question=?, answer=?, answer_type=?, answer_ref=?, note=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (card.question, card.answer or "", card.answer_type, card.answer_ref or "", card.note or "", card_id),
    )
    conn.commit()
    conn.close()
    return {"message": "已更新"}


@app.delete("/api/cards/{card_id}")
def delete_card(card_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM cards WHERE id=?", (card_id,))
    conn.commit()
    conn.close()
    return {"message": "已删除"}


@app.get("/api/stats")
def stats():
    conn = get_conn()
    total = conn.execute("SELECT COUNT(*) n FROM cards").fetchone()["n"]
    rows = conn.execute("""
        SELECT d.slug, d.name, COUNT(cd.card_id) n FROM decks d
        LEFT JOIN card_decks cd ON d.id=cd.deck_id
        WHERE d.is_all=0 GROUP BY d.id
    """).fetchall()
    conn.close()
    return {"total": total, "decks": [dict(r) for r in rows]}


@app.post("/api/reviews")
def submit_review(review: ReviewIn):
    """答一张卡：一条事务同时写样本(reviews)、更新状态(card_state)、推进 tick。"""
    conn = get_conn()
    c = conn.cursor()
    try:
        if review.result not in (0, 1):
            raise HTTPException(400, "result 只能是 0(不会) 或 1(会)")
        if not c.execute("SELECT 1 FROM cards WHERE id=?", (review.card_id,)).fetchone():
            raise HTTPException(404, "卡片不存在")

        tick = get_tick(conn)
        # 1) 答题前的 x 快照（防泄漏的关键：在写本次结果之前算）
        gap, accuracy, streak = calc_x(conn, review.card_id)
        c.execute(
            """INSERT INTO reviews (card_id, result, tick_at, x_gap, x_accuracy, x_streak)
               VALUES (?,?,?,?,?,?)""",
            (review.card_id, review.result, tick, gap, accuracy, streak),
        )

        # 2) 按对错升降级，算下次到期 tick
        state = c.execute(
            "SELECT level FROM card_state WHERE card_id=?", (review.card_id,)
        ).fetchone()
        level = state["level"] if state else 1
        if review.result == 1:                       # 会：升一级，封顶 L4
            new_level = min(level + 1, 4)
            new_streak = streak + 1
        else:                                        # 不会：打回 L1
            new_level = 1
            new_streak = 0
        due_tick = (tick + 1) + LEVEL_INTERVALS[new_level]

        c.execute(
            """INSERT INTO card_state (card_id, level, due_tick, streak, reviews_count)
               VALUES (?,?,?,?,1)
               ON CONFLICT(card_id) DO UPDATE SET
                 level=excluded.level, due_tick=excluded.due_tick,
                 streak=excluded.streak, reviews_count=card_state.reviews_count+1""",
            (review.card_id, new_level, due_tick, new_streak),
        )
        # 3) 全局 tick +1
        c.execute("UPDATE meta SET value=value+1 WHERE key='tick'")
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(500, f"记录答题失败: {exc}")
    finally:
        conn.close()
    return {"card_id": review.card_id, "result": review.result,
            "level": new_level, "due_tick": due_tick, "tick": tick + 1}


@app.get("/api/draw")
def draw(deck: str = "all", mode: str = "curve", exclude: int = 0):
    """记忆曲线抽卡：只从到期的卡里抽，生疏的排前面，同级随机。mode=random 兜底纯随机。
    exclude=当前卡 id，抽下一张时排除它，避免答完/手动抽题又抽回同一张。"""
    import random
    conn = get_conn()
    tick = get_tick(conn)

    # 候选卡 id（沿用题库筛选口径）
    if deck == "all":
        ids = [r["id"] for r in conn.execute("SELECT id FROM cards").fetchall()]
    else:
        ids = [r["id"] for r in conn.execute("""
            SELECT c.id FROM cards c
            JOIN card_decks cd ON c.id=cd.card_id
            JOIN decks d ON d.id=cd.deck_id
            WHERE d.slug=?""", (deck,)).fetchall()]
    state_rows = conn.execute(
        "SELECT card_id, level, due_tick FROM card_state"
    ).fetchall()
    # 每张卡最近一次答题结果：0=错（要插队优先），1=对
    last_rows = conn.execute("""
        SELECT r.card_id, r.result FROM reviews r
        JOIN (SELECT card_id, MAX(id) mid FROM reviews GROUP BY card_id) m
          ON r.id = m.mid
    """).fetchall()
    conn.close()

    if not ids:
        raise HTTPException(404, "当前题库没有卡片")

    # 排除当前卡：候选里去掉 exclude，但题库只有这一张时不排除，避免无卡可抽。
    candidates = [cid for cid in ids if cid != exclude] if exclude else ids
    if not candidates:
        candidates = ids

    if mode == "random":                             # 兜底：退化为原来的纯随机
        card_id = random.choice(candidates)
        return {"card_id": card_id, "mode": "random", "level": None, "pool": len(candidates)}

    level_map = {r["card_id"]: r["level"] for r in state_rows}
    due_map = {r["card_id"]: r["due_tick"] for r in state_rows}
    wrong_map = {r["card_id"]: r["result"] for r in last_rows}
    stated_ids = {r["card_id"] for r in state_rows}

    # 第一优先：新卡（从没答过、无状态的题）先过一遍，避免少数错题把新题全饿死。
    # 用户能持续筛出"未标注"的新题；一张卡答过（无论对错）就有了状态，离开新卡池。
    fresh = [cid for cid in candidates if cid not in stated_ids]
    if fresh:
        card_id = random.choice(fresh)
        return {"card_id": card_id, "mode": "curve", "level": 1,
                "pool": len(fresh), "tick": tick, "source": "new"}

    # 第二优先：新卡都标注过了，才进入复习——从到期卡里抽，生疏优先、错题插队。
    due_pool = [cid for cid in candidates if due_map.get(cid, 0) <= tick]
    pool = due_pool if due_pool else candidates      # 极端情况兜底，避免无卡可抽
    groups = {}
    for cid in pool:
        groups.setdefault(level_map.get(cid, 1), []).append(cid)
    min_level = min(groups)
    top = groups[min_level]
    wrong = [cid for cid in top if wrong_map.get(cid) == 0]
    card_id = random.choice(wrong) if wrong else random.choice(top)
    return {"card_id": card_id, "mode": "curve", "level": min_level,
            "pool": len(pool), "tick": tick, "wrong_first": bool(wrong),
            "source": "review"}


@app.get("/api/dataset")
def dataset():
    """导出训练样本：x 三特征 + y 结果。"""
    conn = get_conn()
    rows = conn.execute(
        """SELECT card_id, result, x_gap, x_accuracy, x_streak, tick_at, created_at
           FROM reviews ORDER BY id"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/cards/{card_id}/stats")
def card_stats(card_id: int):
    """单张卡的掌握状态，供页面显示 level。"""
    conn = get_conn()
    if not conn.execute("SELECT 1 FROM cards WHERE id=?", (card_id,)).fetchone():
        conn.close()
        raise HTTPException(404, "卡片不存在")
    row = conn.execute(
        "SELECT level, due_tick, streak, reviews_count FROM card_state WHERE card_id=?",
        (card_id,),
    ).fetchone()
    conn.close()
    if not row:
        return {"card_id": card_id, "level": 1, "due_tick": 0,
                "streak": 0, "reviews_count": 0}
    return {"card_id": card_id, **dict(row)}


# 前端静态页面（放在 API 路由之后挂载，避免拦截 /api）
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
