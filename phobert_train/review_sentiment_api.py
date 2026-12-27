# -*- coding: utf-8 -*-
"""
FastAPI dich vu cam xuc review -> diem uy tin mon an (PhoBERT + PyTorch).
Dung best_model.pt da train o Part 1-6 (6 Part, chia 8:2).

Chay:
  .venv\\Scripts\\python.exe -m uvicorn review_sentiment_api:app --host 127.0.0.1 --port 8001
"""
import os
import re
from pathlib import Path

import torch
from fastapi import FastAPI
from pydantic import BaseModel, Field, AliasChoices
from transformers import AutoTokenizer, AutoModelForSequenceClassification

ROOT = Path(__file__).resolve().parent
MODEL_NAME = os.environ.get(
    "PHOBERT_MODEL", "VoVanPhuc/sup-SimCSE-VietNamese-phobert-base"
)
CKPT_PATH = Path(os.environ.get("PHOBERT_CKPT", str(ROOT / "output" / "best_model.pt")))

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME, num_labels=2)
ckpt = torch.load(CKPT_PATH, map_location=DEVICE)
model.load_state_dict(ckpt["model_state_dict"])
model.to(DEVICE).eval()

app = FastAPI(title="PhoBERT Review Sentiment - Nha hang 3TA")


class ReviewItem(BaseModel):
    mon_an_id: int = Field(validation_alias=AliasChoices("mon_an_id", "monAnId", "MonAnId"))
    noi_dung: str = Field(default="", validation_alias=AliasChoices("noi_dung", "noiDung", "NoiDung"))
    so_sao: int = Field(default=5, validation_alias=AliasChoices("so_sao", "soSao", "SoSao"))


class ScoreRequest(BaseModel):
    reviews: list[ReviewItem] = Field(validation_alias=AliasChoices("reviews", "Reviews"))


def chuan_hoa(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).replace("\n", " ")).strip()


@torch.no_grad()
def predict_positive(text: str) -> float:
    if not text.strip():
        return 0.5
    enc = tokenizer(
        chuan_hoa(text), truncation=True, max_length=160, return_tensors="pt"
    ).to(DEVICE)
    prob = torch.softmax(model(**enc).logits, dim=-1).cpu().numpy()[0]
    return float(prob[1])


@app.get("/health")
def health():
    return {"status": "ok", "device": str(DEVICE), "best_epoch": ckpt.get("epoch")}


@app.post("/score-reviews")
def score_reviews(req: ScoreRequest):
    """Tra P(tich cuc) cho tung review, dung de cham diem uy tin mon an."""
    results = []
    for r in req.reviews:
        p = predict_positive(r.noi_dung)
        # Ket hop xac suat PhoBERT va so sao (clamp ve 1..5 de tranh du lieu ngoai le)
        sao = min(5, max(1, r.so_sao))
        diem = round(0.7 * p + 0.3 * (sao / 5.0), 4)
        results.append(
            {"monAnId": r.mon_an_id, "pTichCuc": round(p, 4), "diem": diem}
        )
    return {"results": results}
