# -*- coding: utf-8 -*-
"""
PhoBERT phan loai cam xuc review do an / nha hang (tieng Viet) + PyTorch.
Du lieu thật: guutran/vietnamese-sentiment-analysis-food-reviews (Kaggle)
  vsa_food_rv_train.csv: Comment, Rating (0 = tieu cuc, 1 = tich cuc)

Cau truc 6 Part theo yeu cau:
  Part 1: Import thu vien va cau hinh tham so
  Part 2: Doc du lieu va ma hoa nhan
  Part 3: Khoi tao model, dataset va dataloader
  Part 4: Training va validation
  Part 5: Load best model va danh gia tap test
  Part 6: Du doan tu van ban moi (review moi -> tich cuc / tieu cuc)
"""
import os
import re
import zipfile
import random
import json
from pathlib import Path

# =============================================================================
# PART 1: IMPORT THU VIEN VA CAU HINH THAM SO
# =============================================================================
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from transformers import AutoTokenizer, AutoModelForSequenceClassification, get_linear_schedule_with_warmup

SEED = 42
FAST_CPU = os.environ.get("PHOBERT_FAST_CPU", "0") == "1"
DATA_DIR = Path(os.environ.get("PHOBERT_DATA_DIR", "data"))
OUTPUT_DIR = Path(os.environ.get("PHOBERT_OUTPUT_DIR", "output"))
MODEL_NAME = os.environ.get("PHOBERT_MODEL", "VoVanPhuc/sup-SimCSE-VietNamese-phobert-base")
MAX_LENGTH = 96 if FAST_CPU else 160
BATCH_SIZE = 8 if FAST_CPU else 16
EPOCHS = 1 if FAST_CPU else 5
LEARNING_RATE = 2e-5
WARMUP_RATIO = 0.1
WEIGHT_DECAY = 0.01
TEST_SIZE = 0.2
PATIENCE = 1 if FAST_CPU else 2
MAX_SAMPLES = 3000 if FAST_CPU else None
TEXT_COL = "Comment"
LABEL_COL = "Rating"

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
if torch.cuda.is_available():
    torch.cuda.manual_seed_all(SEED)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 78)
print("PART 1: IMPORT THU VIEN VA CAU HINH THAM SO")
print("=" * 78)
print(f"Thiet bi          : {DEVICE}")
print(f"Mo hinh           : {MODEL_NAME}")
print(f"Chia du lieu      : {1 - TEST_SIZE:.0%} train / {TEST_SIZE:.0%} test")
print(f"Batch / Epoch / LR: {BATCH_SIZE} / {EPOCHS} / {LEARNING_RATE}")
print(f"Seed              : {SEED}")


# =============================================================================
# PART 2: DOC DU LIEU VA MA HOA NHAN
# =============================================================================
def chuan_hoa(text: str) -> str:
    text = str(text).replace("\n", " ").replace("\r", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text.lower()


def khoa_trung(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip().lower())


def doc_du_lieu():
    """Doc vsa_food_rv_train.csv tu thu muc data/ hoac tu zip Kaggle da tai ve."""
    csv_path = DATA_DIR / "vsa_food_rv_train.csv"
    if csv_path.exists():
        df = pd.read_csv(csv_path)
    else:
        zip_path = DATA_DIR / "kaggle_food_reviews.zip"
        with zipfile.ZipFile(zip_path) as z:
            df = pd.read_csv(z.open("vsa_food_rv_train.csv"))
    df = df[[TEXT_COL, LABEL_COL]].copy()
    df[TEXT_COL] = df[TEXT_COL].apply(chuan_hoa)
    df[LABEL_COL] = pd.to_numeric(df[LABEL_COL], errors="coerce")
    df = df.dropna(subset=[TEXT_COL, LABEL_COL])
    df[LABEL_COL] = df[LABEL_COL].astype(int)
    # Khu trùng giữa train/val/test: bo comment co nhan xung dot, giu 1 ban cho comment trung cung nhan
    key = df[TEXT_COL].map(khoa_trung)
    df["_khoa"] = key
    xung_dot = df.groupby("_khoa")[LABEL_COL].transform("nunique") > 1
    df = df[~xung_dot].drop_duplicates(subset=["_khoa"]).drop(columns="_khoa")
    return df.reset_index(drop=True)


print("\n" + "=" * 78)
print("PART 2: DOC DU LIEU VA MA HOA NHAN")
print("=" * 78)
df = doc_du_lieu()
if MAX_SAMPLES is not None and len(df) > MAX_SAMPLES:
    df, _ = train_test_split(df, train_size=MAX_SAMPLES, random_state=SEED, stratify=df[LABEL_COL])
    df = df.reset_index(drop=True)
num_labels = 2  # 0 = tieu cuc, 1 = tich cuc
print(f"Tong mau sau loc : {len(df):,}")
print("Phan bo nhan     :", df[LABEL_COL].value_counts().to_dict())
print("Vi du van ban    :", df.loc[0, TEXT_COL][:120])

train_df, test_df = train_test_split(
    df, test_size=TEST_SIZE, random_state=SEED, stratify=df[LABEL_COL]
)
# Tach 20% cua tap train lam validation de chon best model theo ba_val
fit_df, val_df = train_test_split(
    train_df, test_size=0.2, random_state=SEED, stratify=train_df[LABEL_COL]
)
fit_df = fit_df.reset_index(drop=True)
val_df = val_df.reset_index(drop=True)
test_df = test_df.reset_index(drop=True)
print(f"Train / Val / Test: {len(fit_df):,} / {len(val_df):,} / {len(test_df):,}")


# =============================================================================
# PART 3: KHOI TAO MODEL, DATASET VA DATALOADER
# =============================================================================
class ReviewDataset(Dataset):
    def __init__(self, texts, labels, tokenizer, max_length):
        self.texts = list(texts)
        self.labels = list(labels)
        self.tokenizer = tokenizer
        self.max_length = max_length

    def __len__(self):
        return len(self.texts)

    def __getitem__(self, idx):
        enc = self.tokenizer(
            self.texts[idx],
            truncation=True,
            max_length=self.max_length,
            padding="max_length",
            return_tensors="pt",
        )
        return {
            "input_ids": enc["input_ids"].squeeze(0),
            "attention_mask": enc["attention_mask"].squeeze(0),
            "labels": torch.tensor(self.labels[idx], dtype=torch.long),
        }


print("\n" + "=" * 78)
print("PART 3: KHOI TAO MODEL, DATASET VA DATALOADER")
print("=" * 78)
tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
model = AutoModelForSequenceClassification.from_pretrained(
    MODEL_NAME, num_labels=num_labels, ignore_mismatched_sizes=True
).to(DEVICE)

train_loader = DataLoader(
    ReviewDataset(fit_df[TEXT_COL], fit_df[LABEL_COL], tokenizer, MAX_LENGTH),
    batch_size=BATCH_SIZE, shuffle=True, num_workers=0,
)
val_loader = DataLoader(
    ReviewDataset(val_df[TEXT_COL], val_df[LABEL_COL], tokenizer, MAX_LENGTH),
    batch_size=BATCH_SIZE, shuffle=False, num_workers=0,
)
test_loader = DataLoader(
    ReviewDataset(test_df[TEXT_COL], test_df[LABEL_COL], tokenizer, MAX_LENGTH),
    batch_size=BATCH_SIZE, shuffle=False, num_workers=0,
)

optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
total_steps = len(train_loader) * EPOCHS
scheduler = get_linear_schedule_with_warmup(
    optimizer, num_warmup_steps=int(total_steps * WARMUP_RATIO), num_training_steps=total_steps
)
print(f"Da tao {len(train_loader)} train / {len(val_loader)} val / {len(test_loader)} test batch")


# =============================================================================
# PART 4: TRAINING VA VALIDATION
# =============================================================================
def evaluate(loader):
    model.eval()
    losses, preds, golds, probs = [], [], [], []
    with torch.no_grad():
        for batch in loader:
            output = model(
                input_ids=batch["input_ids"].to(DEVICE),
                attention_mask=batch["attention_mask"].to(DEVICE),
                labels=batch["labels"].to(DEVICE),
            )
            losses.append(output.loss.item())
            prob = torch.softmax(output.logits, dim=-1).cpu().numpy()
            probs.append(prob[:, 1])
            preds.append(prob.argmax(axis=1))
            golds.append(batch["labels"].numpy())
    y_true = np.concatenate(golds)
    y_pred = np.concatenate(preds)
    y_prob = np.concatenate(probs)
    return {
        "loss": float(np.mean(losses)),
        "acc": accuracy_score(y_true, y_pred),
        "auc": roc_auc_score(y_true, y_prob),
        "recall": recall_score(y_true, y_pred, average="binary", zero_division=0),
        "ba": balanced_accuracy_score(y_true, y_pred),
    }


print("\n" + "=" * 78)
print("PART 4: TRAINING VA VALIDATION")
print("=" * 78)
print(f"{'Epoch':>5} | {'loss':>7} | {'acc':>7} | {'auc':>7} | {'recall':>7} | {'ba':>7} | {'ba_val':>7}")
print("-" * 78)

best_ba_val = -1.0
no_improve = 0
history = []
BEST_MODEL_PATH = OUTPUT_DIR / "best_model.pt"

for epoch in range(1, EPOCHS + 1):
    model.train()
    train_losses = []
    for batch in train_loader:
        optimizer.zero_grad()
        output = model(
            input_ids=batch["input_ids"].to(DEVICE),
            attention_mask=batch["attention_mask"].to(DEVICE),
            labels=batch["labels"].to(DEVICE),
        )
        output.loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        scheduler.step()
        train_losses.append(output.loss.item())

    tr = evaluate(train_loader)
    va = evaluate(val_loader)
    row = {
        "epoch": epoch,
        "loss": float(np.mean(train_losses)),
        "acc": tr["acc"],
        "auc": tr["auc"],
        "recall": tr["recall"],
        "ba": tr["ba"],
        "ba_val": va["ba"],
        "acc_val": va["acc"],
        "auc_val": va["auc"],
        "recall_val": va["recall"],
        "loss_val": va["loss"],
    }
    history.append(row)
    print(f"{epoch:>5} | {row['loss']:>7.4f} | {row['acc']:>7.4f} | {row['auc']:>7.4f} | "
          f"{row['recall']:>7.4f} | {row['ba']:>7.4f} | {row['ba_val']:>7.4f}")

    if va["ba"] > best_ba_val:
        best_ba_val = va["ba"]
        no_improve = 0
        torch.save({"model_state_dict": model.state_dict(), "epoch": epoch,
                    "ba_val": best_ba_val, "labels": ["Tieu cuc", "Tich cuc"]}, BEST_MODEL_PATH)
    else:
        no_improve += 1
        if no_improve >= PATIENCE:
            print(f"\nEarly stopping tai epoch {epoch} (khong cai thien {PATIENCE} epoch lien tiep).")
            break

with open(OUTPUT_DIR / "training_history.json", "w", encoding="utf-8") as f:
    json.dump(history, f, ensure_ascii=False, indent=2)


# =============================================================================
# PART 5: LOAD BEST MODEL VA DANH GIA TAP TEST
# =============================================================================
print("\n" + "=" * 78)
print("PART 5: LOAD BEST MODEL VA DANH GIA TAP TEST")
print("=" * 78)
ckpt = torch.load(BEST_MODEL_PATH, map_location=DEVICE)
model.load_state_dict(ckpt["model_state_dict"])
test_metrics = evaluate(test_loader)
print(f"Best epoch  : {ckpt['epoch']}  (ba_val = {ckpt['ba_val']:.4f})")
print(f"Test loss   : {test_metrics['loss']:.4f}")
print(f"Test acc    : {test_metrics['acc']:.4f}")
print(f"Test auc    : {test_metrics['auc']:.4f}")
print(f"Test recall : {test_metrics['recall']:.4f}")
print(f"Test ba     : {test_metrics['ba']:.4f}")

with open(OUTPUT_DIR / "test_metrics.json", "w", encoding="utf-8") as f:
    json.dump(test_metrics, f, ensure_ascii=False, indent=2)


# =============================================================================
# PART 6: DU DOAN TU VAN BAN MOI
# =============================================================================
def du_doan_van_ban_moi(text: str):
    model.eval()
    enc = tokenizer(chuan_hoa(text), truncation=True, max_length=MAX_LENGTH,
                    return_tensors="pt").to(DEVICE)
    with torch.no_grad():
        prob = torch.softmax(model(**enc).logits, dim=-1).cpu().numpy()[0]
    nhan = "Tich cuc" if prob.argmax() == 1 else "Tieu cuc"
    return nhan, float(prob.max())


print("\n" + "=" * 78)
print("PART 6: DU DOAN TU VAN BAN MOI")
print("=" * 78)
mau = [
    "Món ăn cực kỳ ngon, hải sản tươi, phục vụ tận tâm, nhất định sẽ quay lại!",
    "Lẩu đắt và chán, nhân viên chậm, không đáng tiền.",
]
for s in mau:
    nhan, do_tin = du_doan_van_ban_moi(s)
    print(f"Input : {s}")
    print(f"Ket qua: {nhan} (do tin = {do_tin:.3f})\n")
