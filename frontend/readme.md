# 记忆卡片

**主动回忆训练**的抽卡答题记忆应用。
支持把题目加入不同题库反复过。
支持记忆曲线式复习。

> 前端：原生 HTML / CSS / JavaScript　后端：FastAPI + SQLite

---

## 页面截图

> 截图文件放在 `screenshots/` 目录，文件名见该目录下的 `README.md`。

**首页 · 卡片正面**

![首页](./screenshots/home.png)

**点击翻面 · 查看答案**

![查看答案](./screenshots/answer.png)

---

## 功能特性

- **抽认卡复习**：点击卡片（或按空格）翻面查看答案，再次点击收起。
- **多题库管理**：内置「全部题库」「疑难点题库」「高频面试题库」，可在卡片上一键加入 / 移出。
- **题库切换**：顶部 Tab 切换题库，右上角显示当前进度。
- **组件答案**：答案可以是富文本 / 图片，也可以是 `question/NN.html` 里的 SVG 图示（通过 iframe 渲染）。
- **固定题目**：锁定某一道组件题反复查看，方便集中攻克薄弱点。
- **快捷键**：`空格` 翻面，`→` 下一题，`Esc` 关闭弹窗。

---

## 技术栈

| 部分 | 技术 |
| --- | --- |
| 前端 | 原生 HTML / CSS / JavaScript（Web Component） |
| 后端 | FastAPI + Uvicorn |
| 数据库 | SQLite（`backend/cards.db`） |

---

## 启动方式汇总

项目有两种启动方式。日常使用推荐让 FastAPI 同时提供 API 和前端静态文件，前端单独启动适合只调试页面样式。

### 方式一：后端同时托管前端（推荐）

在项目根目录执行：

```bash
cd backend
# macOS / Linux，首次使用时执行一次
python3 -m venv .venv
source .venv/bin/activate
# Windows PowerShell，首次使用时执行一次
# python -m venv .venv
# .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8123
```

然后访问 <http://127.0.0.1:8123>。这个进程会同时提供：

- 前端页面：<http://127.0.0.1:8123>
- API 文档：<http://127.0.0.1:8123/docs>
- 接口地址：`http://127.0.0.1:8123/api/...`

如果 `8123` 端口已被占用，可以改用 `18123`：

```bash
python -m uvicorn main:app --reload --port 18123
```

前端会自动探测 `8123` 和 `18123` 这两个本地 API 端口。停止服务时在终端按 `Ctrl+C`。

### 方式二：前后端分别启动

先启动后端。在一个终端执行：

```bash
cd backend
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1
python -m uvicorn main:app --reload --port 8123
```

再启动前端。在另一个终端执行：

```bash
cd frontend
python -m http.server 5500
```

然后访问 <http://127.0.0.1:5500>。前端页面会把 API 请求发送到 `8123`，后端已配置跨域访问。

只用 `file://` 直接打开 `index.html` 不适合作为完整运行方式，因为组件答案 iframe 和静态资源需要 HTTP 服务。调试前端时使用上面的静态服务器即可。

### 题目同步

启动后端前后都可以同步题目。在项目根目录执行：

```bash
python3 backend/sync_questions.py
```

同步完成后刷新页面即可看到更新结果。

---

## 题目管理脚本

`scripts/` 目录提供几个 Python 脚本，管理题目文件并同步到数据库。以下命令都在项目根目录执行。

### 核心概念：id 与题号分离

- **id（稳定编号）**：每道题一经创建就固定不变，等于 `question/NN.html` 文件名，也是数据库里卡片的身份。所有数据记录（答题流水、题库归类、掌握状态）都挂在 id 上。
- **题号（前台展示）**：只用于前台显示，等于该题在 `questions.json` 里的位置（第几个就是几号）。

因此你可以随时插入 / 移动 / 删除题目让题号自动重排，而 **html 文件名、数据库记录、已加入的题库归类都不会变动**——这正是 `scripts/reorder.py` 解决的问题。

### `scripts/reorder.py` — 调整题号 / 顺序（推荐，交互式）

```bash
# 进入交互菜单：查看列表，按提示插入 / 移动 / 交换 / 删除
python scripts/reorder.py

# 或直接用命令行
python scripts/reorder.py list                                 # 列出全部（题号 / id / 状态 / html / 标题）
python scripts/reorder.py insert 3 "新题目标题" --tags "标签"    # 在第 3 位插入新题，后面题号自动 +1
python scripts/reorder.py move 5 2                             # 把第 5 题移到第 2 位
python scripts/reorder.py swap 3 4                             # 交换第 3、4 题
python scripts/reorder.py delete 7                             # 删除第 7 题（只移出清单，html 文件保留）

# 加 --sync-db 可在改动后同步到数据库
python scripts/reorder.py --sync-db
```

插入新题时会自动生成 `NN.html` 模板；所有操作只重排题号，绝不动已有 html 文件与数据库记录。

### 网页版可视化编辑器 `reorder.html`（更直观）

不想敲命令时，用浏览器图形界面调整顺序。启动后端后访问：

```
http://127.0.0.1:8123/reorder.html
```

功能：

- 拖动左侧 **⋮⋮**（或点 **↑↓**）调整题目顺序；
- **＋ 新增题目**、**✕ 删除**、点状态徽章切换「已完成 / 待补充」、直接改标题和标签；
- **💾 保存顺序**：写回 `questions.json` 与 `question.md`（新增题会自动生成 html 模板）；
- **⇅ 同步数据库**：把新顺序同步进数据库（`question_no` 更新，题库归类保留）。

> 网页编辑器和 `scripts/reorder.py` 改的是同一份 `questions.json`，两者可混用。

### `scripts/new-question.py` — 新建题目（追加到末尾）

```bash
# 标题在前、id 在后
python scripts/new-question.py "题目标题" 36                    # 指定 id
python scripts/new-question.py --next "题目标题"                 # 自动取下一 id
python scripts/new-question.py --next "回归任务的损失函数有哪些？" --tags "损失函数"

# 重命名 id（会移动 HTML 文件并更新 question.md）
python scripts/new-question.py --rename 36 100 --title "新标题"
```

> 想在中间插入或调整顺序，请用上面的 `reorder.py`；`new-question.py` 适合直接追加到末尾。

### `scripts/generate.py` — 补全 HTML / 重写 question.md

```bash
python scripts/generate.py            # 为缺失的题生成 HTML 模板 + 按位置重写 question.md
python scripts/generate.py --sync-db  # 同时同步到数据库
```

> `question.md` 由 `questions.json` 自动生成，题号 = 数组位置。请勿手动改 `question.md` 来调整顺序——改顺序请用 `reorder.py`。

### 文件说明

| 文件 | 作用 |
| --- | --- |
| `question/questions.json` | 唯一数据源：稳定 id、标题、标签、状态（数组顺序即题号） |
| `question/question.md` | 题目清单（自动生成，题号 = 数组位置；请勿手动改顺序） |
| `question/NN.html` | 每题的答案页面，文件名 = 稳定 id（可手动编辑，用 SVG / 图片等） |

---

## 题目同步规则

`frontend/question/questions.json` 是题目清单的唯一数据源。每道题的稳定 id 对应 `question/NN.html`，并作为数据库卡片的身份（`answer_ref`）；题号等于它在数组里的位置，同步时写入数据库的 `question_no` 字段，供前台展示与排序。

同步规则：

- 只有存在对应 `NN.html` 的题目才会写入数据库，缺失的会跳过并提示。
- 不在 `questions.json` 中的旧 component 卡片会被删除；仍存在的卡片按 id 原地更新题目与题号，保留其题库归类。
- 调整题目顺序只改 `question_no`，id、html、数据库记录都不动——所以随时增删移动题目是安全的。

同步到数据库（两种方式任选其一）：

```bash
python3 backend/sync_questions.py       # 直接操作 DB（需先 `source backend/.venv/bin/activate`）
# 或在页面点「同步题目」，或运行 generate.py --sync-db / reorder.py --sync-db
```

---

## 项目结构

```
memory-cards/
├── backend/
│   ├── main.py            # FastAPI 应用：题库 / 卡片 API + 前端静态托管
│   ├── sync_questions.py  # 从 questions.json 同步题目到数据库（直接操作 DB）
│   ├── requirements.txt
│   └── cards.db           # SQLite 数据库
└── frontend/
    ├── index.html         # 单页入口
    ├── app.js             # 前端逻辑
    ├── style.css
    ├── scripts/           # 题目管理脚本
    │   ├── reorder.py        # 交互式调整题号 / 顺序（推荐）
    │   ├── new-question.py   # 新建 / 重命名题目（追加到末尾）
    │   ├── generate.py       # 补全 HTML / 重写 question.md / 同步数据库
    │   └── qcommon.py        # 以上脚本共用的读写 / 生成逻辑
    ├── question/          # 组件答案：NN.html（按稳定 id 命名）+ question.md（清单）+ questions.json（数据源）
    └── screenshots/       # 页面截图
```

---

## API 速览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/decks` | 题库列表（含卡片数量） |
| `GET` | `/api/cards?deck=all` | 指定题库的卡片 |
| `GET` | `/api/cards/{id}/decks` | 某卡片当前所属题库 |
| `POST` | `/api/cards/{id}/toggle/{deck}` | 把卡片加入 / 移出某题库 |
| `POST` | `/api/sync` | 从 `questions.json` 同步题目 |
| `GET` | `/api/questions` | 题目清单（供网页编辑器读取） |
| `POST` | `/api/questions/save` | 保存网页里的题目顺序 / 编辑 |
| `POST` / `PUT` / `DELETE` | `/api/cards[/{id}]` | 增 / 改 / 删卡片 |
