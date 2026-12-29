# Hệ thống AI Gợi ý Món ăn & Chatbot Tư vấn Thực đơn 3 Module (3TA Restaurant)

Module Machine Learning & AI phục vụ **Đồ án Chuyên ngành** — huấn luyện **Mô hình Phân lớp nhị phân có giám sát (Supervised Binary Classification)** dự đoán xác suất đặt món $P(\text{dat\_mon}=1)$, kết hợp kiến trúc **Chatbot 3 Module** (`Gemini Parser` $\rightarrow$ `Python & Classifier Selector` $\rightarrow$ `Gemini Responder`), tích hợp qua **FastAPI** (cổng `8000`) và **ASP.NET Core 8** (cổng `5188`).

---

## 1. Kiến trúc tổng thể (Tách bạch Model tự train & Pre-trained LLM)

```text
[Dữ liệu thực đơn 33 món (mon_an_features.csv, có cột khau_phan & nhom_nguyen_lieu)]
[Dữ liệu hành vi mô phỏng: 300 khách, 816 phiên, 17.221 tương tác (tuong_tac_nguoi_dung.csv)]
                         │
                         ▼  Chia theo session_id (64% Train / 16% Val / 20% Test, SEED=42)
   [Pipeline Huấn luyện Phân lớp Có Giám sát (src/train_classifier.py)]
    ├─ Logistic Regression (Baseline tuyến tính)
    ├─ Random Forest (Bagging Decision Trees)
    └─ HistGradientBoosting (Gradient Boosted Decision Trees - chiến thắng trên Val & Test)
                         │
                         ▼
        [models/dish_classifier_bundle.joblib + evaluation_metrics.json]
                         │
                         ▼
        [FastAPI Service (api/main.py, cổng 8000)]
         ├─ GET  /health
         ├─ POST /recommend/user    (Dự đoán P(dat_mon=1) xếp hạng Top-K món cho khách)
         ├─ POST /recommend/items   (Kết hợp P(dat_mon=1) + Co-order Similarity theo giỏ)
         └─ POST /chat/recommend    (Chatbot 3 Module):
               1. Parser    (api/parser.py)   : Gemini Structured Output + Pydantic -> JSON
               2. Selector  (api/selector.py) : Code Python + Classifier chọn món, tính khẩu phần & tổng tiền
               3. Responder (api/responder.py): Gemini viết lời tư vấn bám sát danh sách đã chọn
                         │
                         ▼
        [ASP.NET Core 8 Proxy (cổng 5188) + SQL Server (QLBNhaHang)]
         ├─ GET  /api/MonAn/goi-y
         └─ POST /api/MonAn/chat-goi-y (hỗ trợ hội thoại nhiều lượt + khẩu phần ×N + tổng tiền)
```

---

## 2. Dữ liệu & Quy tắc Chống rò rỉ dữ liệu (Anti-Leakage)

- `data/mon_an_features.csv`: **33 món** (24 món ăn, 9 đồ uống), bổ sung cột `khau_phan` (1–4 người/phần) và `nhom_nguyen_lieu` (gom từ 30 nguyên liệu chi tiết về 10 nhóm chuẩn).
- `data/tuong_tac_nguoi_dung.csv`: **17.221 dòng** hành vi (`xem`: 8.186, `them_gio`: 4.546, `dat_mon`: 3.704, `danh_gia`: 785) trên **300 khách hàng** và **816 lượt ghé (`session_id`)**.
- `data/nguoi_dung_mo_phong.csv`: Chứa `kieu_khach_goc` — giữ đúng vai trò "đáp án gốc của bộ mô phỏng", **tuyệt đối không đưa vào làm đặc trưng huấn luyện**.
- **Chia dữ liệu theo `session_id` (`src/prepare_dataset.py`):**
  - `train.csv`: **521 sessions** (63,8%) — 5.195 mẫu `(session_id, mon_an_id)`.
  - `val.csv`: **131 sessions** (16,1%) — 1.324 mẫu `(session_id, mon_an_id)`.
  - `test.csv`: **164 sessions** (20,1%) — 1.667 mẫu `(session_id, mon_an_id)` (có 30 khách cold-start chưa từng xuất hiện ở tập train).
- **Đặc trưng lịch sử khách hàng** tại phiên $s$ (thời điểm $t_s$) chỉ được tổng hợp từ các phiên trước đó ($t < t_s$), không bao giờ gộp hành vi của phiên hiện tại.

---

## 3. Kết quả thực nghiệm trên tập Test độc lập (164 sessions)

| Mô hình | ROC-AUC | PR-AUC | F1-Score | P@3 | R@3 | NDCG@3 | P@5 | R@5 | NDCG@5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Popularity Baseline | — | — | — | 0.2541 | 0.1608 | 0.2598 | 0.2366 | 0.2531 | 0.2744 |
| Logistic Regression | 0.7238 | 0.6954 | 0.6751 | 0.3516 | 0.2157 | 0.3636 | 0.2988 | 0.3090 | 0.3573 |
| Random Forest | 0.7383 | 0.7069 | **0.6908** | 0.3435 | 0.2065 | 0.3580 | 0.3195 | 0.3399 | 0.3738 |
| **HistGradientBoosting** | **0.7417** | **0.7140** | 0.6859 | **0.3577** | 0.2156 | **0.3732** | **0.3329** | **0.3458** | **0.3874** |

- **Re-ranking trong phiên** của `HistGradientBoosting`: `NDCG@3 = 0.6883`, `NDCG@5 = 0.7247`.
- **Phân tách khách cũ vs khách mới (Full-Menu NDCG@5):** Khách có lịch sử đạt `0.4374`, khách mới (Cold-Start) đạt `0.3052` (vẫn cao hơn Popularity Baseline `0.2744` nhờ đặc trưng ngữ cảnh `so_nguoi` và khung giờ).

---

## 4. Hướng dẫn chạy hệ thống

1. Cấu hình Gemini API Key trong `web_DACS/ml/.env` (xem mẫu tại `.env.example`).
2. **Chạy FastAPI (Terminal 1):**
   ```powershell
   .\web_DACS\ml\api\run_api.ps1
   ```
3. **Chạy ASP.NET Core + Frontend (Terminal 2):**
   ```powershell
   cd web_DACS
   $env:ASPNETCORE_ENVIRONMENT="Development"
   dotnet run --urls http://localhost:5188
   ```
4. **Huấn luyện lại model & chạy benchmark 25 câu hỏi:**
   ```powershell
   .\web_DACS\ml\.venv\Scripts\python.exe web_DACS\ml\src\prepare_dataset.py
   .\web_DACS\ml\.venv\Scripts\python.exe web_DACS\ml\src\train_classifier.py
   .\web_DACS\ml\.venv\Scripts\python.exe web_DACS\ml\tests\test_chatbot_25_prompts.py
   ```
