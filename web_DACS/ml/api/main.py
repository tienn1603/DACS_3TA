r"""
FastAPI service cung cấp gợi ý món ăn & Chatbot AI 3 module cho website nhà hàng 3TA.
Chạy mẫu:
    D:\DACS_3TA\DACS_3TA\web_DACS\ml\.venv\Scripts\python.exe -m uvicorn main:app --app-dir web_DACS/ml/api --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from chatbot import recommend_by_chat
from recommender import DishClassifierRecommender


BUNDLE_PATH = Path(__file__).resolve().parent.parent / "models" / "dish_classifier_bundle.joblib"

app = FastAPI(
    title="3TA Restaurant AI Recommendation & Chatbot API",
    description=(
        "API gợi ý món ăn sử dụng Mô hình Phân lớp có giám sát (HistGradientBoosting) "
        "kết hợp Chatbot 3 module (Gemini Parser -> Python Selector -> Gemini Responder)"
    ),
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5188",
        "http://127.0.0.1:5188",
        "http://localhost:5501",
        "http://127.0.0.1:5501",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

try:
    recommender = DishClassifierRecommender(BUNDLE_PATH)
except Exception as exc:  # pragma: no cover
    recommender = None
    _load_error = str(exc)
else:
    _load_error = None


class RecommendItemsRequest(BaseModel):
    mon_an_ids: list[int] = Field(default_factory=list, description="Danh sách ID món khách đang chọn")
    user_id: str | None = Field(default=None)
    history_mon_an_ids: list[int] | None = Field(default=None)
    top_k: int = Field(default=5, ge=1, le=20, description="Số món gợi ý cần trả về")


class RecommendUserRequest(BaseModel):
    user_id: str | None = Field(default=None, description="UserId của khách đăng nhập")
    history_mon_an_ids: list[int] | None = Field(default=None, description="Lịch sử MonAnId đã đặt từ SQL Server")
    so_nguoi: int = Field(default=2, ge=1, le=60)
    top_k: int = Field(default=5, ge=1, le=20, description="Số món gợi ý cần trả về")


class RecommendedDish(BaseModel):
    mon_an_id: int
    ten_mon: str
    score: float
    ly_do: str
    so_luong: int = 1
    don_gia: int | None = None
    thanh_tien: int | None = None


class RecommendItemsResponse(BaseModel):
    items: list[RecommendedDish]


class RecommendUserResponse(BaseModel):
    nguon: Literal["lich_su_that", "user_da_train", "cold_start"]
    items: list[RecommendedDish]


class ChatTurnInput(BaseModel):
    role: Literal["user", "assistant"] = "user"
    content: str = ""
    mon_an_ids: list[int] = Field(default_factory=list)


class ChatRecommendRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=600, description="Tin nhắn yêu cầu gợi ý của khách")
    user_id: str | None = Field(default=None)
    history_mon_an_ids: list[int] | None = Field(default=None)
    cart_mon_an_ids: list[int] | None = Field(default=None)
    chat_history: list[ChatTurnInput] | None = Field(default=None, description="Các lượt hội thoại gần nhất")
    top_k: int = Field(default=6, ge=1, le=15)


class ChatRecommendResponse(BaseModel):
    reply: str
    items: list[RecommendedDish]
    tong_tien: int = 0
    so_nguoi: int | None = None
    trong_ngan_sach: bool = True
    parser_source: str = ""
    responder_source: str = ""


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Kiểm tra trạng thái API và mô hình phân lớp đã nạp."""
    if recommender is None:
        raise HTTPException(status_code=503, detail=f"Model chưa sẵn sàng: {_load_error}")
    winner_test = recommender.test_metrics.get(recommender.winner_name, {})
    return {
        "status": "ok",
        "model_algorithm": recommender.winner_name,
        "model_params": recommender.winner_params,
        "so_mon": len(recommender.item_ids),
        "so_user_train": len(recommender.train_user_orders),
        "test_roc_auc": winner_test.get("roc_auc"),
        "test_pr_auc": winner_test.get("pr_auc"),
        "test_ndcg_at_5": winner_test.get("full_menu_top5", {}).get("ndcg"),
        "bundle_path": str(BUNDLE_PATH),
    }


@app.post("/recommend/items", response_model=RecommendItemsResponse)
def recommend_items(request: RecommendItemsRequest) -> RecommendItemsResponse:
    """Tình huống A: gợi ý món liên quan theo danh sách món đang chọn trong giỏ."""
    if recommender is None:
        raise HTTPException(status_code=503, detail=f"Model chưa sẵn sàng: {_load_error}")

    recs = recommender.recommend_by_items(
        mon_an_ids=request.mon_an_ids,
        top_k=request.top_k,
        user_id=request.user_id,
        history_mon_an_ids=request.history_mon_an_ids,
    )
    return RecommendItemsResponse(items=[RecommendedDish(**r) for r in recs])


@app.post("/recommend/user", response_model=RecommendUserResponse)
def recommend_user(request: RecommendUserRequest) -> RecommendUserResponse:
    """Tình huống B: gợi ý Top-K món theo xác suất đặt món của khách hàng."""
    if recommender is None:
        raise HTTPException(status_code=503, detail=f"Model chưa sẵn sàng: {_load_error}")

    nguon, recs = recommender.recommend_for_user(
        user_id=request.user_id,
        history_mon_an_ids=request.history_mon_an_ids,
        top_k=request.top_k,
        so_nguoi=request.so_nguoi,
    )
    return RecommendUserResponse(nguon=nguon, items=[RecommendedDish(**r) for r in recs])


@app.post("/chat/recommend", response_model=ChatRecommendResponse)
def chat_recommend(request: ChatRecommendRequest) -> ChatRecommendResponse:
    """Chatbot 3 module: Gemini Parser -> Python & Classifier Selector -> Gemini Responder."""
    if recommender is None:
        raise HTTPException(status_code=503, detail=f"Model chưa sẵn sàng: {_load_error}")

    history_dicts = [t.model_dump() for t in (request.chat_history or [])]
    reply, recs, meta = recommend_by_chat(
        recommender=recommender,
        message=request.message,
        user_id=request.user_id,
        history_mon_an_ids=request.history_mon_an_ids,
        cart_mon_an_ids=request.cart_mon_an_ids,
        top_k=request.top_k,
        chat_history=history_dicts,
    )
    return ChatRecommendResponse(
        reply=reply,
        items=[RecommendedDish(**r) for r in recs],
        tong_tien=meta["tong_tien"],
        so_nguoi=meta["so_nguoi"],
        trong_ngan_sach=meta["trong_ngan_sach"],
        parser_source=meta["parser_source"],
        responder_source=meta["responder_source"],
    )
