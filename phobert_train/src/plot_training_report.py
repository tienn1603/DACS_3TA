# -*- coding: utf-8 -*-
"""Ve bieu do va bang so lieu tu output/training_history.json + test_metrics.json phuc vu bao cao."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
REPORT = ROOT / "report_charts"
REPORT.mkdir(exist_ok=True)

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

history = json.loads((OUT / "training_history.json").read_text(encoding="utf-8"))
test = json.loads((OUT / "test_metrics.json").read_text(encoding="utf-8"))

epochs = [h["epoch"] for h in history]


def save(fig, name):
    path = REPORT / name
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(path)


# ── Bieu do 1: Loss va cac metric train/val ─────────────────────────
fig, axes = plt.subplots(2, 2, figsize=(11, 7.2))
fig.suptitle("PhoBERT Training - Food Review Sentiment (Chia 64/16/20)",
             fontsize=13, fontweight="bold", y=0.98)

panels = [
    (axes[0, 0], "loss", "loss_val", "Loss", "Train / Validation Loss"),
    (axes[0, 1], "acc", "acc_val", "Accuracy", "Accuracy"),
    (axes[1, 0], "auc", "auc_val", "ROC-AUC", "ROC-AUC"),
    (axes[1, 1], "ba", "ba_val", "Balanced Accuracy", "Balanced Accuracy"),
]
for ax, train_key, val_key, ylabel, title in panels:
    ax.plot(epochs, [h[train_key] for h in history], "o-", color="#1f6feb", lw=2, label="Train")
    ax.plot(epochs, [h[val_key] for h in history], "s--", color="#ff7b29", lw=2, label="Validation")
    best = max(range(len(history)), key=lambda i: history[i]["ba_val"])
    if val_key == "ba_val":
        ax.axvline(epochs[best], color="#2da44e", ls=":", lw=1.6,
                   label=f"Best epoch = {epochs[best]}")
    ax.set_title(title, fontsize=10.5, fontweight="bold")
    ax.set_xlabel("Epoch", fontsize=9)
    ax.set_ylabel(ylabel, fontsize=9)
    ax.set_xticks(epochs)
    ax.grid(alpha=0.3, ls="--")
    ax.legend(fontsize=8, loc="best")
    ax.spines[["top", "right"]].set_visible(False)

fig.tight_layout(rect=[0, 0, 1, 0.95], h_pad=1.8, w_pad=1.5)
save(fig, "hinh_bieu_do_huan_luyen.png")


# ── Bieu do 2: So sanh tap test + bang chi tiet 5 epoch ───────────
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.6),
                               gridspec_kw={"width_ratios": [1, 1.45]})
fig.suptitle("Ket qua danh gia mo hinh PhoBERT", fontsize=13, fontweight="bold", y=0.99)

metric_names = ["acc", "auc", "recall", "ba"]
values = [test[k] for k in metric_names]
colors = ["#1f6feb", "#2da44e", "#ff7b29", "#8957e5"]
bars = ax1.bar(metric_names, values, color=colors, width=0.6)
ax1.set_ylim(0, 1.08)
ax1.set_ylabel("Gia tri", fontsize=9)
ax1.set_title("Tap test (best_model.pt)", fontsize=10.5, fontweight="bold")
ax1.grid(axis="y", alpha=0.3, ls="--")
ax1.spines[["top", "right"]].set_visible(False)
for b, v in zip(bars, values):
    ax1.text(b.get_x() + b.get_width() / 2, v + 0.02, f"{v:.4f}",
             ha="center", va="bottom", fontsize=8.5, fontweight="bold")

col_labels = ["Epoch", "Loss", "Acc", "AUC", "Recall", "BA", "BA_val"]
rows = [[h["epoch"], f"{h['loss']:.4f}", f"{h['acc']:.4f}", f"{h['auc']:.4f}",
         f"{h['recall']:.4f}", f"{h['ba']:.4f}", f"{h['ba_val']:.4f}"] for h in history]
ax2.axis("off")
ax2.set_title("Lich su huấn luyện theo epoch", fontsize=10.5, fontweight="bold", pad=10)
table = ax2.table(cellText=rows, colLabels=col_labels, cellLoc="center", loc="center",
                  colWidths=[0.10, 0.14, 0.14, 0.14, 0.15, 0.14, 0.16])
table.auto_set_font_size(False)
table.set_fontsize(8.5)
table.scale(1.0, 1.5)
for (r, c), cell in table.get_celld().items():
    cell.set_edgecolor("#d0d7de")
    if r == 0:
        cell.set_facecolor("#1f6feb")
        cell.set_text_props(color="white", fontweight="bold")
    elif r == 2:  # best epoch = 2
        cell.set_facecolor("#ddf4e4")
        cell.set_text_props(fontweight="bold")

ax2.text(0.5, 0.04,
         "Best epoch = 2 (BA_val = 0.8811)  |  Test: acc 0.9214, auc 0.9436, recall 0.9642, ba 0.8801",
         transform=ax2.transAxes, ha="center", fontsize=8.2, color="#444d56")

fig.tight_layout(rect=[0, 0, 1, 0.93], w_pad=2)
save(fig, "hinh_so_lieu_tong_hop.png")
