#!/usr/bin/env python3
"""交互式题目顺序 / 题号管理工具。

核心理念
--------
把「稳定的内部 id」和「前台展示的题号」彻底分开：

- id   ：稳定不变。等于 question/NN.html 文件名，也是数据库里卡片的身份。
         所有数据记录（答题流水、题库归类、掌握状态）都挂在 id 上，永不改变。
- 题号 ：只用于前台展示，等于该题在 questions.json 里的位置（第几个就是几号）。

因此你可以随时插入 / 移动 / 删除题目：题号会自动重排，但 html 文件名、数据库记录、
已加入的题库归类全都不受影响——不会像过去那样一改题号就牵连一堆文件。

用法
----
  python scripts/reorder.py                     # 进入交互菜单
  python scripts/reorder.py list                # 列出当前题目
  python scripts/reorder.py insert 3 "标题" --tags "标签"   # 在第 3 个位置插入新题
  python scripts/reorder.py move 5 2            # 把第 5 个题移到第 2 个位置
  python scripts/reorder.py swap 3 4            # 交换第 3、4 个题
  python scripts/reorder.py delete 7            # 删除第 7 个题（只移出清单，html 文件保留）
  --sync-db                                     # 每次改动后同步到数据库
"""

import argparse
import sys

import qcommon as q


def show(data):
    """打印当前题目清单：位置(题号) / 稳定id / 状态 / html文件名 / 标题。"""
    if not data:
        print("（清单为空）")
        return
    width = len(str(len(data)))
    print(f"{'题号'.ljust(width)}  {'id':>6}  {'状态':<4}  html     标题")
    print("-" * (width + 30))
    for i, item in enumerate(data):
        no = str(i + 1).ljust(width)
        status = "done" if item.get("status") == "done" else "待补"
        print(f"{no}  {item['id']:>6}  {status:<4}  {q.html_ref(item['id'])}.html   {item['title']}")


def _slot(prompt, data):
    """读入一个 1 基位置，做范围校验，返回下标。"""
    n = len(data)
    while True:
        raw = input(prompt).strip()
        if not raw.isdigit():
            print("  请输入数字。")
            continue
        pos = int(raw)
        if not 1 <= pos <= n:
            print(f"  超出范围，请输入 1~{n}。")
            continue
        return pos - 1


def cmd_insert(data, pos, title, tags, sync):
    """在 1 基位置 pos 插入新题（放在该位置现有题目之前）。"""
    title = title.strip()
    if not title:
        raise SystemExit("标题不能为空")
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    new_item = {
        "id": q.fresh_id(data),          # 稳定 id，绝不复用、绝不重排
        "title": title,
        "tags": tag_list,
        "status": "pending",
    }
    data.insert(pos - 1, new_item)
    q.finalize(data, sync=sync)
    print(f"✓ 已在第 {pos} 位插入：{new_item['id']}. {title}")
    if not q.html_path(new_item["id"]).exists():
        print(f"  （已生成 {q.html_ref(new_item['id'])}.html 模板，去填内容吧）")


def cmd_move(data, frm, to, sync):
    """把第 frm 个题移到第 to 个位置。"""
    item = data.pop(frm - 1)
    data.insert(to - 1, item)
    q.finalize(data, sync=sync)
    print(f"✓ 已把「{item['title']}」从第 {frm} 位移到第 {to} 位")


def cmd_swap(data, a, b, sync):
    data[a - 1], data[b - 1] = data[b - 1], data[a - 1]
    q.finalize(data, sync=sync)
    print(f"✓ 已交换第 {a}、{b} 位")


def cmd_delete(data, pos, sync):
    """从清单移除（html 文件保留，数据库里对应卡片下次同步会清掉）。"""
    item = data.pop(pos - 1)
    q.finalize(data, sync=sync)
    print(f"✓ 已从清单移除第 {pos} 题：{item['title']}")
    print(f"  提示：{q.html_ref(item['id'])}.html 文件仍保留；如需彻底删除可手动删文件。")


def _menu(sync):
    """交互式菜单循环。"""
    data = q.load_questions()
    while True:
        print("\n" + "=" * 40)
        show(data)
        print("-" * 40)
        print("操作： i=插入  m=移动  s=交换  d=删除  q=退出")
        choice = input("选择> ").strip().lower()
        if choice in ("q", "", "quit", "exit"):
            break
        try:
            if choice == "i":
                pos = _slot("插入到第几位（新题放在该位之前）> ", data)
                title = input("标题> ")
                tags = input("标签（逗号分隔，可空）> ")
                cmd_insert(data, pos, title, tags, sync)
            elif choice == "m":
                frm = _slot("移动第几位> ", data)
                to = _slot("移动到第几位> ", data)
                cmd_move(data, frm, to, sync)
            elif choice == "s":
                a = _slot("交换第几位> ", data)
                b = _slot("与第几位交换> ", data)
                cmd_swap(data, a, b, sync)
            elif choice == "d":
                pos = _slot("删除第几位> ", data)
                confirm = input(f"确认移除「{data[pos - 1]['title']}」? (y/N) ").strip().lower()
                if confirm == "y":
                    cmd_delete(data, pos, sync)
            else:
                print("无效选择。")
        except (KeyboardInterrupt, EOFError):
            print()
            break
        # 重新读取，保证菜单始终反映磁盘最新状态
        data = q.load_questions()
    print("已退出。")


def main():
    parser = argparse.ArgumentParser(
        description="交互式题目顺序/题号管理（id 稳定，题号=位置，随意增删移动）"
    )
    parser.add_argument("--sync-db", action="store_true", help="改动后同步到数据库")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("list", help="列出当前题目")

    p_insert = sub.add_parser("insert", help="在第 pos 个位置插入新题")
    p_insert.add_argument("pos", type=int, help="插入位置（1 基，新题放在该位之前）")
    p_insert.add_argument("title", help="新题标题")
    p_insert.add_argument("--tags", default="", help="标签，逗号分隔")

    p_move = sub.add_parser("move", help="把第 frm 个题移到第 to 个位置")
    p_move.add_argument("frm", type=int, help="源位置（1 基）")
    p_move.add_argument("to", type=int, help="目标位置（1 基）")

    p_swap = sub.add_parser("swap", help="交换第 a、b 个题")
    p_swap.add_argument("a", type=int, help="位置 a（1 基）")
    p_swap.add_argument("b", type=int, help="位置 b（1 基）")

    p_delete = sub.add_parser("delete", help="删除第 pos 个题（只移出清单，html 文件保留）")
    p_delete.add_argument("pos", type=int, help="位置（1 基）")

    args = parser.parse_args()

    if not q.QUESTION_MD.is_file():
        raise SystemExit(f"找不到 {q.QUESTION_MD}")

    if args.command == "list":
        show(q.load_questions())
    elif args.command == "insert":
        cmd_insert(q.load_questions(), args.pos, args.title, args.tags, args.sync_db)
    elif args.command == "move":
        cmd_move(q.load_questions(), args.frm, args.to, args.sync_db)
    elif args.command == "swap":
        cmd_swap(q.load_questions(), args.a, args.b, args.sync_db)
    elif args.command == "delete":
        cmd_delete(q.load_questions(), args.pos, args.sync_db)
    else:
        _menu(args.sync_db)


if __name__ == "__main__":
    main()
