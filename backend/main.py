"""记忆卡片后端：FastAPI + SQLite（本地数据库）"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import sqlite3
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
    """)
    # Add answer-component fields to existing databases without rewriting old card records.
    columns = {row[1] for row in c.execute("PRAGMA table_info(cards)").fetchall()}
    if "answer_type" not in columns:
        c.execute("ALTER TABLE cards ADD COLUMN answer_type TEXT NOT NULL DEFAULT 'text'")
    if "answer_ref" not in columns:
        c.execute("ALTER TABLE cards ADD COLUMN answer_ref TEXT DEFAULT ''")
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


@app.post("/api/sync")
def sync_questions():
    """从 question/question.md 解析固定题目并同步到卡片库（component 类型，按编号对应 NN.html）。"""
    if not QUESTION_MD.is_file():
        raise HTTPException(404, "question.md 不存在")
    pattern = re.compile(r"^\s*(\d+)\.\s+(\S.*?)\s*$")
    added = updated = skipped = 0
    conn = get_conn()
    c = conn.cursor()
    for line in QUESTION_MD.read_text(encoding="utf-8").splitlines():
        m = pattern.match(line)
        if not m:
            continue
        ref = f"{int(m.group(1)):02d}"
        question = m.group(2).strip()
        # 只有存在对应 NN.html 的题目才作为 component 卡片写入
        if not (FRONTEND_DIR / "question" / f"{ref}.html").is_file():
            skipped += 1
            continue
        existing = c.execute(
            "SELECT id FROM cards WHERE answer_type='component' AND answer_ref=?", (ref,)
        ).fetchone()
        if existing:
            c.execute(
                "UPDATE cards SET question=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (question, existing["id"]),
            )
            updated += 1
        else:
            c.execute(
                "INSERT INTO cards (question, answer, answer_type, answer_ref, note) VALUES (?,?,?,?,?)",
                (question, "", "component", ref, ""),
            )
            added += 1
    conn.commit()
    total = c.execute("SELECT COUNT(*) n FROM cards").fetchone()["n"]
    conn.close()
    return {"added": added, "updated": updated, "skipped": skipped, "total": total}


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


# 前端静态页面（放在 API 路由之后挂载，避免拦截 /api）
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
