# -*- coding: utf-8 -*-
"""Danh gia chi tiet best_model.pt tren tap test (gia nguyen phep chia 64/16/20, seed=42).
Khong train lai, khong ghi de file output cu.
"""
import json
import os
import re
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import (
    accuracy_score, average_precision_score, balanced_accuracy_score,
    classification_report, confusion_matrix, precision_recall_curve,
    recall_score, roc_auc_score, roc_curve,
)
from sklearn.model_selection import train_test_split
from transformers import AutoTokenizer, AutoModelForSequenceClassification

plt.rcParams["font.family"] = "Arial"
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
DATA_DIR = ROOT / "data"
MODEL_NAME = os.environ.get("PHOBERT_MODEL", "VoVanPhuc/sup-SimCSE-VietNamese-phobert-base")
MAX_LENGTH = 160
BATCH_SIZE = 16
SEED = 42
TEST_SIZE = 0.2
LABELS = ["Tiêu cực", "Tích cực"]


def chuan_hoa(text: str) -> str:
    text = str(text).replace("\n", " ").replace("\r", " ")
    return re.sub(r"\s+", " ", text).strip().lower()


def normalize_leak(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip().lower())


def load_df():
    csv_path = DATA_DIR / "vsa_food_rv_train.csv"
    if csv_path.exists():
        df = pd.read_csv(csv_path)
    else:
        with zipfile.ZipFile(DATA_DIR / "kaggle_food_reviews.zip") as z:
            df = pd.read_csv(z.open("vsa_food_rv_train.csv"))
    df = df[["Comment", "Rating"]].copy()
    df["Comment"] = df["Comment"].apply(chuan_hoa)
    df["Rating"] = pd.to_numeric(df["Rating"], errors="coerce")
    df = df.dropna(subset=["Comment", "Rating"]).reset_index(drop=True)
    df["Rating"] = df["Rating"].astype(int)
    # Cung phep khu trung nhu Part 2 cua train_phobert.py
    df["_khoa"] = df["Comment"].map(normalize_leak)
    xung_dot = df.groupby("_khoa")["Rating"].transform("nunique") > 1
    df = df[~xung_dot].drop_duplicates(subset=["_khoa"]).drop(columns="_khoa")
    return df.reset_index(drop=True)


def metrics(y_true, y_pred, y_prob):
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "support": int(len(y_true)),
        "so_mau_tieu_cuc": int(tn + fn),
        "so_mau_tich_cuc": int(fp + tp),
        "acc": round(float(accuracy_score(y_true, y_pred)), 4),
        "auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "recall": round(float(recall_score(y_true, y_pred, average="binary", zero_division=0)), 4),
        "specificity": round(float(tn / (tn + fp)) if (tn + fp) else 0.0, 4),
        "ba": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
    }


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    df = load_df()
    train_df, test_df = train_test_split(
        df, test_size=TEST_SIZE, random_state=SEED, stratify=df["Rating"]
    )
    fit_df, val_df = train_test_split(
        train_df, test_size=0.2, random_state=SEED, stratify=train_df["Rating"]
    )
    fit_df, val_df, test_df = [d.reset_index(drop=True) for d in (fit_df, val_df, test_df)]
    print(f"Chia 64/16/20: fit={len(fit_df)}, val={len(val_df)}, test={len(test_df)}")
    print(f"Thiet bi: {device}")

    # ── PhoBERT inference ────────────────────────────────────────────────
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME, num_labels=2)
    ckpt = torch.load(OUT / "best_model.pt", map_location=device)
    model.load_state_dict(ckpt["model_state_dict"])
    model.to(device).eval()

    texts = test_df["Comment"].tolist()
    probs = []
    with torch.no_grad():
        for i in range(0, len(texts), BATCH_SIZE):
            enc = tokenizer(texts[i:i + BATCH_SIZE], truncation=True, max_length=MAX_LENGTH,
                            padding="max_length", return_tensors="pt").to(device)
            p = torch.softmax(model(**enc).logits, dim=-1).cpu().numpy()[:, 1]
            probs.extend(p.tolist())
    probs = np.array(probs)
    y_true = test_df["Rating"].to_numpy()
    y_pred = (probs >= 0.5).astype(int)

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    report = classification_report(y_true, y_pred, target_names=LABELS,
                                   labels=[0, 1], digits=4, output_dict=True)
    pr_auc = float(average_precision_score(y_true, probs))
    m = metrics(y_true, y_pred, probs)

    (OUT / "test_confusion_matrix.json").write_text(json.dumps({
        "labels": LABELS,
        "chia_du_lieu": "64/16/20 (fit/val/test), random_state=42, stratify",
        "best_epoch": ckpt.get("epoch"),
        "ma_tran_nham_lan": cm.tolist(),
        "giai_thich": {
            "tn_tieu_cuc_dung": int(cm[0, 0]), "fp_tieu_cuc_thanh_tich_cuc": int(cm[0, 1]),
            "fn_tich_cuc_thanh_tieu_cuc": int(cm[1, 0]), "tp_tich_cuc_dung": int(cm[1, 1]),
        },
        "chi_so": m,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    (OUT / "test_classification_report.json").write_text(json.dumps({
        "chia_du_lieu": "64/16/20 (fit/val/test), random_state=42, stratify",
        "best_epoch": ckpt.get("epoch"),
        "pr_auc": round(pr_auc, 4),
        "per_class": {
            LABELS[c]: {
                "precision": round(report[LABELS[c]]["precision"], 4),
                "recall": round(report[LABELS[c]]["recall"], 4),
                "f1_score": round(report[LABELS[c]]["f1-score"], 4),
                "support": int(report[LABELS[c]]["support"]),
            } for c in [0, 1]
        },
        "macro_avg": {
            "precision": round(report["macro avg"]["precision"], 4),
            "recall": round(report["macro avg"]["recall"], 4),
            "f1_score": round(report["macro avg"]["f1-score"], 4),
            "support": int(report["macro avg"]["support"]),
        },
        "weighted_avg": {
            "precision": round(report["weighted avg"]["precision"], 4),
            "recall": round(report["weighted avg"]["recall"], 4),
            "f1_score": round(report["weighted avg"]["f1-score"], 4),
            "support": int(report["weighted avg"]["support"]),
        },
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # ── Hình 1: Heatmap ───────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(5.4, 4.4))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1], LABELS); ax.set_yticks([0, 1], LABELS)
    ax.set_xlabel("Nhãn dự đoán", fontsize=10); ax.set_ylabel("Nhãn thực tế", fontsize=10)
    ax.set_title("Ma trận nhầm lẫn trên tập kiểm tra\n(PhoBERT · Chia 64/16/20)",
                 fontsize=11, fontweight="bold")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() * 0.55 else "#1f2937",
                    fontsize=14, fontweight="bold")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(OUT / "test_confusion_matrix.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # ── Hình 2 & 3: ROC, PR ───────────────────────────────────────────────
    fpr, tpr, _ = roc_curve(y_true, probs)
    prec, rec, _ = precision_recall_curve(y_true, probs)
    for name, x, y, xlabel, ylabel, title, val in [
        ("test_roc_curve.png", fpr, tpr, "Tỉ lệ dương giả (FPR)", "Tỉ lệ dương thật (TPR)",
         "Đường ROC trên tập kiểm tra\n(PhoBERT · Chia 64/16/20)", f"ROC-AUC = {m['auc']:.4f}"),
        ("test_pr_curve.png", rec, prec, "Recall (lớp Tích cực)", "Precision (lớp Tích cực)",
         "Đường Precision–Recall trên tập kiểm tra\n(PhoBERT · Chia 64/16/20)", f"PR-AUC = {pr_auc:.4f}"),
    ]:
        fig, ax = plt.subplots(figsize=(6, 4.6))
        ax.plot(x, y, color="#1f6feb", lw=2.2, label=val)
        if "roc" in name:
            ax.plot([0, 1], [0, 1], "k--", lw=1, alpha=0.5, label="Ngẫu nhiên")
        ax.set_xlabel(xlabel, fontsize=10); ax.set_ylabel(ylabel, fontsize=10)
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.grid(alpha=0.3, ls="--"); ax.legend(fontsize=10, loc="lower left" if "roc" in name else "best")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(OUT / name, dpi=200, bbox_inches="tight", facecolor="white")
        plt.close(fig)

    # ── 2. Kiểm tra rò rỉ ─────────────────────────────────────────────────
    fit_key = fit_df["Comment"].map(normalize_leak)
    val_key = val_df["Comment"].map(normalize_leak)
    train_key = pd.concat([fit_key, val_key], ignore_index=True)
    train_label = pd.concat([fit_df["Rating"], val_df["Rating"]], ignore_index=True)
    test_key = test_df["Comment"].map(normalize_leak)

    dup_in_train = test_key.isin(set(train_key)).to_numpy()
    train_label_by_key = {}
    for k, lb in zip(train_key, train_label):
        train_label_by_key.setdefault(k, set()).add(int(lb))
    conflict_mask = test_key.map(lambda k: k in train_label_by_key and len(train_label_by_key[k]) > 1).to_numpy()
    conflict_examples = test_df.loc[conflict_mask, ["Comment", "Rating"]].copy()
    conflict_examples["nhan_trong_train"] = conflict_examples["Comment"].map(
        lambda c: sorted(train_label_by_key.get(normalize_leak(c), set()))
    )

    leak = {
        "chuan_hoa": "chữ thường, strip, gộp khoảng trắng",
        "so_review_test": int(len(test_df)),
        "so_test_trung_train_val": int(dup_in_train.sum()),
        "ti_le_test_trung": round(float(dup_in_train.mean()), 4),
        "so_comment_trung_nhung_khac_nhan": int(conflict_mask.sum()),
        "vi_du_trung_khac_nhan": conflict_examples.head(10).to_dict(orient="records"),
        "nhom_trung": metrics(y_true[dup_in_train], y_pred[dup_in_train], probs[dup_in_train]) if dup_in_train.any() else None,
        "nhom_khong_trung": metrics(y_true[~dup_in_train], y_pred[~dup_in_train], probs[~dup_in_train]) if (~dup_in_train).any() else None,
    }
    (OUT / "test_leakage_check.json").write_text(
        json.dumps(leak, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    # Đã khử trùng ở Part 2 nên không còn baseline TF-IDF theo yêu cầu
    # ── 4. CSV phân tích lỗi ──────────────────────────────────────────────
    err = test_df.copy()
    err["xac_suat_tich_cuc"] = np.round(probs, 4)
    err["du_doan"] = y_pred
    err["trung_train_val"] = dup_in_train
    cols = ["Comment", "Rating", "du_doan", "xac_suat_tich_cuc", "trung_train_val"]
    neg_to_pos = err[(err["Rating"] == 0) & (err["du_doan"] == 1)].sort_values(
        "xac_suat_tich_cuc", ascending=False)[cols].head(20)
    pos_to_neg = err[(err["Rating"] == 1) & (err["du_doan"] == 0)].sort_values(
        "xac_suat_tich_cuc", ascending=True)[cols].head(20)
    neg_to_pos.to_csv(OUT / "loi_tieu_cuc_thanh_tich_cuc.csv", index=False, encoding="utf-8-sig")
    pos_to_neg.to_csv(OUT / "loi_tich_cuc_thanh_tieu_cuc.csv", index=False, encoding="utf-8-sig")

    # ── 5. Bảng tóm tắt ───────────────────────────────────────────────────
    print("\n" + "=" * 96)
    print("BẢNG TÓM TẮT — Chia 64/16/20, random_state=42, stratify | Best epoch =", ckpt.get("epoch"))
    print("=" * 96)
    hdr = f"{'Mô hình / Nhóm':<38} | {'Acc':>7} | {'AUC':>7} | {'PR-AUC':>7} | {'Recall':>7} | {'Spec':>7} | {'BA':>7} | {'n':>6}"
    print(hdr); print("-" * len(hdr))
    rows = [("PhoBERT (toàn bộ test)", m),
            ("PhoBERT · test TRÙNG train/val", leak["nhom_trung"]),
            ("PhoBERT · test KHÔNG TRÙNG", leak["nhom_khong_trung"]),
]
    for name, r in rows:
        if r is None: continue
        print(f"{name:<38} | {r['acc']:7.4f} | {r['auc']:7.4f} | {r['pr_auc']:7.4f} | {r['recall']:7.4f} | {r['specificity']:7.4f} | {r['ba']:7.4f} | {r['support']:6,}")
    print("-" * len(hdr))
    print(f"\nMa trận nhầm lẫn (hàng=thực tế, cột=dự đoán): TN={cm[0,0]}, FP={cm[0,1]}, FN={cm[1,0]}, TP={cm[1,1]}")
    for c in [0, 1]:
        p = report[LABELS[c]]
        print(f"  {LABELS[c]:<10} precision={p['precision']:.4f} recall={p['recall']:.4f} f1={p['f1-score']:.4f} support={int(p['support']):,}")
    print(f"\nRò rỉ: {leak['so_test_trung_train_val']:,}/{leak['so_review_test']:,} test trùng train/val ({leak['ti_le_test_trung']:.2%}); "
          f"comment trùng nhưng khác nhãn: {leak['so_comment_trung_nhung_khac_nhan']}")
    print(f"Lỗi: âm→dương={((y_true==0)&(y_pred==1)).sum()}, dương→âm={((y_true==1)&(y_pred==0)).sum()}")


if __name__ == "__main__":
    main()
