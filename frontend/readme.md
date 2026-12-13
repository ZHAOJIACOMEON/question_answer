# 记忆卡片

一个用于**主动回忆训练**的抽认卡（Flashcard）应用。点击卡片翻面查看答案，支持把题目加入不同题库反复过，尤其适合机器学习面试与知识点背诵。

> 前端：原生 HTML / CSS / JavaScript　后端：FastAPI + SQLite

---

## 页面截图

> 截图文件放在 `screenshots/` 目录，文件名见该目录下的 `README.md`。

**首页 · 卡片正面**

![首页](./screenshots/home.png)

**点击翻面 · 查看答案**

![查看答案](./screenshots/answer.png)

**组件答案 · SVG 图示（iframe 渲染）**

![组件答案](./screenshots/component.png)

**题库流转 · 加入 / 移出题库**

![题库流转](./screenshots/decks.png)

**固定题目 · 选择并查看指定题**

![固定题目](./screenshots/fixed.png)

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

## 题目同步规则

`frontend/question/question.md` 是题目清单的唯一数据源：每条带编号的题目（如 `1. 线性关系如何理解？`）对应 `frontend/question/01.html`。

规则：

- 编号后需有点号 + 空格（如 `1. `），否则视为说明文字忽略。
- 只有存在对应 `NN.html` 的题目才会写入，缺失的会跳过并提示。
- 不在 `question.md` 中的旧卡片会被删除；仍存在的编号会更新题目文字并保留其题库归类。

---

## 项目结构

```
memory-cards/
├── backend/
│   ├── main.py            # FastAPI 应用：题库 / 卡片 API + 前端静态托管
│   ├── sync_questions.py  # 从 question.md 同步题目到数据库
│   ├── requirements.txt
│   └── cards.db           # SQLite 数据库
└── frontend/
    ├── index.html         # 单页入口
    ├── app.js             # 前端逻辑
    ├── style.css
    ├── question/          # 组件答案：NN.html（SVG 图示）+ question.md（题目清单）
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
| `POST` | `/api/sync` | 从 `question.md` 同步题目 |
| `POST` / `PUT` / `DELETE` | `/api/cards[/{id}]` | 增 / 改 / 删卡片 |
