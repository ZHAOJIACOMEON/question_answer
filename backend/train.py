"""
独立训练脚本：读 cards.db 的 reviews 样本，训练 MyNet，打印每轮 loss。

用法（在 backend 目录下）：
    python train.py

数据来自你在页面上答「会/不会」积累的样本：
    x = [x_gap, x_accuracy, x_streak]（答题前的三个特征）
    y = result（会=1 / 不会=0）

网络结构沿用 day08 的 MyNet：3 → 3(sigmoid) → 2(relu) → 2。
唯一改动：去掉了 day08 forward 末尾的 softmax。
原因：这里用 nn.CrossEntropyLoss，它内部已自带 softmax；
若网络再输出 softmax，等于做了两次，loss 会算错且降不下去。
"""
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader

DB_PATH = Path(__file__).resolve().parent / "cards.db"
EPOCHS = 30
BATCH_SIZE = 4
LR = 0.01


class MyNet(nn.Module):
    """与 day08 相同的结构，输出层不带 softmax。"""

    def __init__(self):
        super().__init__()
        self.linear1 = nn.Linear(3, 3)
        nn.init.xavier_normal_(self.linear1.weight)
        nn.init.constant_(self.linear1.bias, 0)

        self.linear2 = nn.Linear(3, 2)
        nn.init.kaiming_normal_(self.linear2.weight)
        nn.init.constant_(self.linear2.bias, 0)

        self.out = nn.Linear(2, 2)
        nn.init.normal_(self.out.weight)
        nn.init.constant_(self.out.bias, 0)

    def forward(self, x):
        x = torch.sigmoid(self.linear1(x))
        x = torch.relu(self.linear2(x))
        return self.out(x)          # 原始打分(logits)，交给 CrossEntropyLoss


class ReviewDataset(Dataset):
    """把 reviews 表读成 Tensor，并对 x 做标准化。"""

    def __init__(self):
        import sqlite3
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """SELECT x_gap, x_accuracy, x_streak, result
               FROM reviews ORDER BY id"""
        ).fetchall()
        conn.close()
        if not rows:
            raise RuntimeError("reviews 表还没有样本，请先在页面上答几张卡再训练。")
        if len(rows) < 10:
            print(f"警告：只有 {len(rows)} 条样本，数据太少容易过拟合，先凑够几十条再看结果。")

        raw_x = [[r["x_gap"], r["x_accuracy"], r["x_streak"]] for r in rows]
        raw_y = [r["result"] for r in rows]

        # 标准化 (x - 均值) / 标准差：三个特征量纲不同，不归一化会被大数带偏
        tensors = torch.tensor(raw_x, dtype=torch.float32)
        self.mean = tensors.mean(dim=0)
        self.std = tensors.std(dim=0).clamp_min(1e-6)   # 防止除零
        self.x = (tensors - self.mean) / self.std
        # 分类标签必须是 long，float 会报错
        self.y = torch.tensor(raw_y, dtype=torch.long)

    def __len__(self):
        return len(self.y)

    def __getitem__(self, i):
        return self.x[i], self.y[i]


def main():
    dataset = ReviewDataset()
    loader = DataLoader(dataset, batch_size=BATCH_SIZE, shuffle=True)

    model = MyNet()
    loss_fn = nn.CrossEntropyLoss()
    opt = torch.optim.SGD(model.parameters(), lr=LR)

    print(f"样本数：{len(dataset)}   均值：{dataset.mean.tolist()}   标准差：{dataset.std.tolist()}")
    print("-" * 46)
    for epoch in range(1, EPOCHS + 1):
        epoch_loss = 0.0
        for x, y in loader:
            y_pre = model(x)
            loss = loss_fn(y_pre, y)
            opt.zero_grad()
            loss.backward()
            opt.step()
            epoch_loss += loss.item()
        print(f"第 {epoch:2d} 轮  loss = {epoch_loss / len(loader):.4f}")
    print("-" * 46)
    print("训练完成。观察 loss 是否整体下降；样本少时下降未必代表真能预测。")


if __name__ == "__main__":
    main()
