# BÁO CÁO KỸ THUẬT & HỌC THUẬT: HỆ THỐNG AI GỢI Ý MÓN ĂN VÀ CHATBOT TƯ VẤN THỰC ĐƠN (NHÀ HÀNG HẢI SẢN 3TA)

Tài liệu này tổng hợp toàn bộ cơ sở lý thuyết, nguồn gốc tập dữ liệu, quy trình huấn luyện mô hình Machine Learning có giám sát, kết quả thực nghiệm và kiến trúc Chatbot 3 module để phục vụ **viết báo cáo Đồ án Chuyên ngành** và **trả lời vấn đáp trước Giảng viên hướng dẫn**.

*(Bản lưu trực tiếp trong thư mục dự án: [BAO_CAO_MODEL_AI_3TA.md](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/BAO_CAO_MODEL_AI_3TA.md))*

---

## 1. Tổng quan bài toán & Phân tách ranh giới công nghệ

Hệ thống AI của website **Nhà hàng Hải sản 3TA** giải quyết hai nhu cầu thực tế trên web đặt bàn trực tuyến:
1. **Gợi ý món ăn cá nhân hóa (Recommendation Engine):** Tự động xếp hạng Top-$K$ món ăn phù hợp với từng thực khách và ngữ cảnh bữa ăn trên trang chủ, trang thực đơn và giỏ món.
2. **Chatbot tư vấn thực đơn tự nhiên (Conversational Menu Assistant):** Hiểu yêu cầu tiếng Việt phức tạp (ví dụ: *"lên bàn 6 người đủ món chính, đồ uống, tráng miệng tầm 3000k"*, câu hỏi nối tiếp *"gợi ý tráng miệng hợp với các món vừa chọn"*, lọc dị ứng, kiêng cay/béo).

> [!IMPORTANT]
> **Phân định rạch ròi giữa Model tự huấn luyện (Self-trained ML) và Mô hình ngôn ngữ lớn có sẵn (Pre-trained LLM):**
> - **Mô hình tự huấn luyện từ thuật toán Machine Learning:** Bài toán được phát biểu dưới dạng **Phân lớp nhị phân có giám sát (Supervised Binary Classification)** dự đoán xác suất đặt món $P(y = 1 \mid \mathbf{x})$. Nhóm tự xây dựng tập đặc trưng $\mathbf{x}$, chia tập dữ liệu và huấn luyện 3 thuật toán (`Logistic Regression`, `Random Forest`, `HistGradientBoosting`) bằng thư viện `scikit-learn` để sinh ra file mô hình riêng của nhà hàng (`dish_classifier_bundle.joblib`).
> - **Mô hình ngôn ngữ lớn có sẵn (Gemini API — `gemini-3.5-flash-lite`):** **Không** dùng để tự bịa gợi ý món hay thay thế model tự train, mà chỉ đảm nhận xử lý ngôn ngữ tự nhiên ở hai đầu của Chatbot (`Parser` bóc tách câu tiếng Việt ra JSON và `Responder` diễn đạt câu trả lời). Khâu chọn món, chấm điểm xác suất, tính khẩu phần và cộng tổng tiền do **100% code Python (`Selector`) kết hợp với Model phân lớp tự train** quyết định.

```mermaid
flowchart TD
    subgraph Offline["1. Quy trình Huấn luyện Offline (Machine Learning tự train)"]
        D1["Thực đơn 33 món (mon_an_features.csv)"] --> FE["Trích xuất 24 nhóm đặc trưng (Chống rò rỉ dữ liệu)"]
        D2["Hành vi tương tác 816 phiên (tuong_tac_nguoi_dung.csv)"] --> SPLIT["Chia theo session_id: Train 64% / Val 16% / Test 20%"]
        SPLIT --> FE
        FE --> ALG["Huấn luyện & So sánh: Logistic Regression | Random Forest | HistGradientBoosting"]
        ALG --> BUNDLE["Model đã train: dish_classifier_bundle.joblib"]
    end

    subgraph Online["2. Phục vụ Online (FastAPI cổng 8000 + ASP.NET Core cổng 5188)"]
        U["Thực khách trên Website 3TA"] -->|"Trang chủ / Giỏ hàng"| REC["Recommender Engine"]
        BUNDLE --> REC
        U -->|"Nhắn tin tiếng Việt"| M1["Module 1: Parser (Gemini Structured Output + Pydantic)"]
        M1 -->|"JSON chuẩn hóa"| M2["Module 2: Selector (Python + Model phân lớp tự train)"]
        BUNDLE --> M2
        M2 -->|"Danh sách món + Số lượng khẩu phần + Tổng tiền chính xác"| M3["Module 3: Responder (Gemini Grounded Generation)"]
        M3 --> U
    end
```

---

## 2. Nguồn gốc & Cấu trúc Tập dữ liệu

Do website nhà hàng 3TA mới xây dựng chưa có lịch sử giao dịch thật quy mô hàng chục nghìn lượt của khách hàng thực tế, bộ dữ liệu huấn luyện là **Tập dữ liệu hành vi đặt món nhà hàng hải sản mô phỏng có kiểm soát (Synthetic Restaurant Interaction Dataset)** được thiết kế bám sát thực đơn thật trong SQL Server (`Database: QLBNhaHang`, bảng `MonAns`).

### 2.1. Danh sách các tập tin dữ liệu trong `web_DACS/ml/data/`

| Tên tập tin | Quy mô | Vai trò & Cấu trúc cột chính |
|---|---:|---|
| [mon_an_features.csv](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/data/mon_an_features.csv) | **33 món** (24 Food, 9 Drink) | Khớp 1-1 với `MonAnId` (`1..33`) trong SQL Server. Gồm 11 thuộc tính: `mon_an_id`, `ten_mon`, `loai`, `gia` (`12.000đ` – `520.000đ`), `nhom_mon` (12 nhóm), `nguyen_lieu_chinh`, `vi` (8 vị), `muc_gia` (`thap`/`vua`/`cao`), `phu_hop_do_uong`, **`khau_phan`** (`1..4` người/phần) và **`nhom_nguyen_lieu`** (gom chuẩn hóa từ 30 nguyên liệu chi tiết về 10 họ nguyên liệu). |
| [tuong_tac_nguoi_dung.csv](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/data/tuong_tac_nguoi_dung.csv) | **17.221 dòng** (300 khách, 816 phiên) | Log sự kiện theo thời gian (`2026-09-01` đến `2026-12-08`) gồm 9 cột: `tuong_tac_id`, `user_id` (`1..300`), `session_id` (`1..816`), `thoi_gian`, `mon_an_id`, `hanh_dong`, `so_luong`, `so_nguoi`, `diem_danh_gia`. Phân bố hành động theo phễu thực tế: `xem` (**8.186**), `them_gio` (**4.546**), `dat_mon` (**3.704**), `danh_gia` (**785**, từ 1–5 sao). |
| [nguoi_dung_mo_phong.csv](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/data/nguoi_dung_mo_phong.csv) | **300 dòng** | Bảng tham chiếu gốc của trình mô phỏng (`user_id`, `kieu_khach_goc`, `so_lan_ghe` với 7 nhóm gu ẩm thực ẩn như `gia_dinh_lau`, `thich_cay`, `thich_thanh`, `sang_trong`, `tiet_kiem`...). **TUYỆT ĐỐI KHÔNG đưa vào làm feature huấn luyện** vì ngoài đời thực hệ thống không biết sẵn nhãn ẩn của khách. |

### 2.2. Chiến lược chia dữ liệu chống rò rỉ (Session-based Split)

Thực hiện tại [prepare_dataset.py](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/src/prepare_dataset.py) với `SEED = 42`:
- **Chia theo đơn vị phiên ghé quán (`session_id`)**, tuyệt đối **không** chia ngẫu nhiên theo từng dòng sự kiện (vì nếu hành động `them_gio` nằm ở tập Train còn hành động `dat_mon` của cùng phiên đó nằm ở tập Test sẽ gây rò rỉ dữ liệu).
- Tỷ lệ chia hai bước `80:20` rồi `80:20` tạo ra ba tập độc lập hoàn toàn về `session_id`:
  - **[train.csv](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/data/train.csv):** **521 phiên** (63,8%) — 10.923 dòng sự kiện $\rightarrow$ **5.195 cặp mẫu** `(session_id, mon_an_id)`, tỷ lệ đặt món $y=1$ chiếm **45,0%** (2.339 mẫu dương).
  - **[val.csv](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/data/val.csv):** **131 phiên** (16,1%) — 2.759 dòng sự kiện $\rightarrow$ **1.324 cặp mẫu** (`y=1`: 44,4%) — dùng để chọn siêu tham số và ngưỡng phân lớp tối ưu F1.
  - **[test.csv](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/data/test.csv):** **164 phiên** (20,1%) — 3.539 dòng sự kiện $\rightarrow$ **1.667 cặp mẫu** (`y=1`: 46,6%), trong đó có **30 khách hàng mới (Cold-Start)** chưa từng xuất hiện trong `train.csv`. Tập `test.csv` chỉ được chạm vào đúng 1 lần cuối cùng để báo cáo kết quả.

---

## 3. Phát biểu Toán học, Thiết kế Đặc trưng & Thuật toán Huấn luyện

### 3.1. Phát biểu bài toán Phân lớp nhị phân (Supervised Binary Classification)

- **Đơn vị mẫu quan sát:** Mỗi cặp `(session_id s, mon_an_id m)` mà thực khách có tương tác trong phiên $s$.
- **Nhãn mục tiêu $y_{s,m} \in \{0, 1\}$:**

$$y_{s,m} = \begin{cases} 1 & \text{nếu khách thực sự đặt món } m \text{ trong phiên } s \text{ (hanh\_dong = 'dat\_mon')} \\ 0 & \text{nếu khách chỉ xem hoặc thêm vào giỏ rồi bỏ qua} \end{cases}$$

- **Mục tiêu của mô hình:** Học hàm ước lượng xác suất $\hat{p}_{s,m} = P(y_{s,m} = 1 \mid \mathbf{x}_{s,m})$. Khi phục vụ gợi ý trên web cho một khách hàng $u$ ở ngữ cảnh hiện tại $c$, mô hình chấm $\hat{p}_{c,m}$ cho toàn bộ $M = 33$ món trong thực đơn và sắp xếp giảm dần để lấy Top-$K$.

### 3.2. Thiết kế 24 nhóm Đặc trưng đầu vào ($\mathbf{x}_{s,m}$) & Quy tắc Anti-Leakage

Toàn bộ đặc trưng trong [train_classifier.py](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/src/train_classifier.py) được thiết kế sao cho **luôn sẵn có trước khi khách chọn món ở phiên mới** (không dùng các hành động `xem`/`them_gio` của chính phiên đang dự đoán):

1. **Đặc trưng nội tại của món ăn (8 biến gốc $\rightarrow$ One-Hot & số thực):**
   - Biến số: `gia_tram_nghin` ($\text{gia} / 100.000$), `khau_phan`, `phu_hop_do_uong`.
   - Biến phân loại (One-Hot Encoding): `loai` (`Food`/`Drink`), `nhom_mon` (12 nhóm), `nhom_nguyen_lieu` (10 họ nguyên liệu), `vi` (8 vị), `muc_gia` (3 mức).
2. **Đặc trưng ngữ cảnh bữa ăn (5 biến):**
   - `so_nguoi` (quy mô bàn), `gio_an` (0–23), `cuoi_tuan` (Thứ 7/CN = 1), `khung_gio` (`trua`/`chieu`/`toi`), và đặc trưng tương tác `ty_le_khau_phan_ban` $= \frac{\text{khau\_phan}}{\text{so\_nguoi}}$ (giúp mô hình nhận biết bàn đông người ưu tiên lẩu hoặc hải sản đĩa lớn).
3. **Thống kê tiên nghiệm của món ăn (3 biến — CHỈ tính trên `train.csv`):**
   - `dish_train_order_rate`: Tỷ lệ chuyển đổi đặt món có làm trơn Bayesian $\frac{\text{orders}_m + 5 \cdot \bar{p}}{\text{views}_m + 5}$.
   - `dish_train_popularity`: Tần suất được đặt chuẩn hóa $[0, 1]$ trên tập Train.
   - `dish_train_avg_rating`: Điểm sao đánh giá trung bình làm trơn Bayesian trên tập Train.
4. **Đặc trưng lịch sử gu cá nhân của khách (8 biến — CHỈ tính từ các phiên quá khứ $t < t_s$):**
   - `user_is_cold_start` ($1$ nếu khách chưa có phiên đặt món nào trước thời điểm $t_s$, $0$ nếu khách quen).
   - `user_past_orders_log` $= \ln(1 + N_{\text{past}})$.
   - Tỷ lệ khớp sở thích lịch sử của khách với món đang xét: `user_vi_affinity`, `user_nhom_mon_affinity`, `user_muc_gia_affinity`, `user_nhom_nl_affinity`, `user_exact_dish_affinity` (tần suất gọi lại đúng món đó), và `user_price_diff_norm` (độ lệch giá món so với mức chi tiêu trung bình trước đây của khách).

### 3.3. Các thuật toán Huấn luyện & So sánh

Nhóm huấn luyện và tinh chỉnh siêu tham số trên tập `Validation` cho **3 thuật toán Machine Learning phân lớp** cùng **1 Baseline phi học máy**:
1. **Popularity Baseline:** Xếp hạng cố định theo độ phổ biến món ăn trên tập Train (không cá nhân hóa).
2. **Logistic Regression (`C = 0.1`, `StandardScaler` + `OneHotEncoder`):** Mô hình tuyến tính có điều chuẩn $L_2$, đóng vai trò baseline học máy dễ diễn giải trọng số.
3. **Random Forest (`n_estimators = 250`, `max_depth = 8`, `min_samples_leaf = 8`):** Mô hình tập hợp cây quyết định theo cơ chế Bagging, bắt được quan hệ phi tuyến.
4. **HistGradientBoosting (`learning_rate = 0.03`, `max_leaf_nodes = 15`, `min_samples_leaf = 25`, `l2_regularization = 1.0`):** Thuật toán **Gradient Boosted Decision Trees dạng Histogram** (cùng họ thuật toán với LightGBM trong `scikit-learn`), xây dựng chuỗi cây quyết định nối tiếp nhau để tối ưu hàm mất mát Log-Loss, học rất tốt các tương tác bậc cao như *(khách quen thích vị chua cay + đi bàn 6 người buổi tối $\rightarrow$ xác suất gọi Lẩu Thái Tomyum 81%)*.

---

## 4. Kết quả Thực nghiệm & Đánh giá Mô hình

Số liệu trích xuất trực tiếp từ [evaluation_metrics.json](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/models/evaluation_metrics.json) trên **tập Test độc lập (164 phiên, 1.667 mẫu)**:

### 4.1. Bảng so sánh toàn diện trên tập Test (Classification & Full-Menu Ranking 33 món)

| Mô hình | ROC-AUC | PR-AUC | F1-Score | Precision@3 | Recall@3 | NDCG@3 | Precision@5 | Recall@5 | NDCG@5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Popularity Baseline | — | — | — | 0.2541 | 0.1608 | 0.2598 | 0.2366 | 0.2531 | 0.2744 |
| Logistic Regression | 0.7238 | 0.6954 | 0.6751 | 0.3516 | 0.2157 | 0.3636 | 0.2988 | 0.3090 | 0.3573 |
| Random Forest | 0.7383 | 0.7069 | **0.6908** | 0.3435 | 0.2065 | 0.3580 | 0.3195 | 0.3399 | 0.3738 |
| **HistGradientBoosting** *(Được chọn)* | **0.7417** | **0.7140** | 0.6859 | **0.3577** | **0.2156** | **0.3732** | **0.3329** | **0.3458** | **0.3874** |

### 4.2. Phân tích ý nghĩa kết quả

1. **Vượt trội rõ rệt so với gợi ý theo độ phổ biến:** `HistGradientBoosting` đạt `Full-Menu NDCG@5 = 0.3874`, **tăng +41,2%** so với `Popularity Baseline` (`0.2744`), và `Precision@3 = 0.3577` (**tăng +40,8%** so với `0.2541`).
2. **Hiệu quả xếp hạng lại trong phiên (Session Candidate Re-ranking):** Trên tập các món khách cân nhắc trong phiên, `HistGradientBoosting` đạt **`NDCG@3 = 0.6883`** và **`NDCG@5 = 0.7247`**.
3. **Khả năng cá nhân hóa & xử lý Cold-Start:**
   - Nhóm **khách quay lại (Returning Users)** đạt `Full-Menu NDCG@5 = 0.4374` — chứng minh mô hình thực sự học được khẩu vị cá nhân từ các phiên trước.
   - Nhóm **30 khách mới hoàn toàn (Cold-Start Users)** trên tập Test vẫn đạt `Full-Menu NDCG@5 = 0.3052` (cao hơn Popularity Baseline `0.2744`) nhờ tận dụng tốt ngữ cảnh `so_nguoi`, khung giờ ăn và đặc trưng khẩu phần món.
4. **Chỉ số `ROC-AUC = 0.7417` hợp lý về mặt học thuật:** Trong bài toán dự đoán hành vi người dùng có nhiễu tự nhiên, mức AUC `0.72 – 0.75` phản ánh mô hình học đúng quy luật xác suất mà **không bị rò rỉ nhãn** (nếu bị data leakage, AUC thường vọt bất thường lên `> 0.98`).

---

## 5. Kiến trúc Chatbot 3 Module ("LLM bóc tách — Code chọn món — LLM viết lời")

Để khắc phục triệt để nhược điểm của LLM thuần (hay bịa món ngoài thực đơn, tính nhầm tổng tiền, hoặc bỏ sót đồ uống/tráng miệng), Chatbot tại `/chat/recommend` ([chatbot.py](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/api/chatbot.py)) được chia thành **3 module độc lập**:

```mermaid
sequenceDiagram
    participant K as Thực khách (siteShell.js)
    participant NET as ASP.NET Core (RecommendationService.cs)
    participant P as Module 1: Parser (parser.py + Gemini)
    participant S as Module 2: Selector (selector.py + Classifier)
    participant R as Module 3: Responder (responder.py + Gemini)

    K->>NET: Gửi câu chat + Lịch sử hội thoại (chatHistory)
    NET->>P: Chuyển tiếp message + lịch sử món khách từng đặt từ SQL Server
    P-->>S: Trả về JSON ParsedChatIntent (đã kiểm tra Pydantic Schema)
    Note over S: 1. Lọc cứng dị ứng, kiêng vị, nhóm món<br/>2. Chấm P(dat_mon=1) bằng HistGradientBoosting<br/>3. Quy đổi số lượng theo khau_phan & so_nguoi<br/>4. Cân đối ngân sách & cộng tổng tiền bằng Python
    S-->>R: SelectionResult (Danh sách món, số lượng, thành tiền, tổng cộng)
    R-->>NET: Câu tư vấn tiếng Việt bám sát 100% danh sách món đã chốt
    NET-->>K: Hiển thị lời tư vấn + Thẻ món ăn xN + Tổng tiền + Nút Thêm tất cả
```

- **Module 1 — `Parser` ([parser.py](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/api/parser.py)):** Gọi Gemini Structured Output ép kiểu theo schema Pydantic `ParsedChatIntent` (`so_nguoi`, `ngan_sach_tong`, `gia_toi_da_moi_mon`, `vi_yeu_thich`, `vi_khong_thich`, `nguyen_lieu_kieng`, `can_mon_chinh`, `can_do_uong`, `can_trang_mieng`, `ngu_canh_mon_truoc`). Kèm cơ chế `fallback_parse_intent` bằng Regex ranh giới từ (`\b`) khi mất mạng hoặc hết hạn mức RPM.
- **Module 2 — `Selector` ([selector.py](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/api/selector.py)):** 100% thuật toán Python + điểm xác suất từ `DishClassifierRecommender` ([recommender.py](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/api/recommender.py)). Tự động phân bổ cấu trúc bàn tiệc (Khai vị $\rightarrow$ Nướng $\rightarrow$ Hấp $\rightarrow$ Xào/Rang $\rightarrow$ Lẩu $\rightarrow$ Tráng miệng $\rightarrow$ Đồ uống), tính `so_luong` dựa trên `khau_phan` và cộng tiền chính xác tuyệt đối.
- **Module 3 — `Responder` ([responder.py](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/api/responder.py)):** Nhận danh sách đã chốt và viết đoạn tư vấn ngắn gọn 2–4 câu, bị khóa chặt bởi quy tắc chống ảo giác (chỉ được nhắc tên món và đúng tổng tiền Python đã tính).
- **Kiểm thử định lượng ([test_chatbot_25_prompts.py](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/tests/test_chatbot_25_prompts.py)):** Đánh giá trên 25 kịch bản tiếng Việt đa dạng (bàn 6–10 người kèm ngân sách, hỏi nối tiếp tráng miệng/đồ uống, lọc dị ứng tôm/cua/cá, kiêng cay/béo, hỏi giờ mở cửa...) đạt **96% – 100% PASS** (lưu chi tiết tại [chatbot_benchmark_25.json](file:///d:/DACS_3TA/DACS_3TA/web_DACS/ml/models/chatbot_benchmark_25.json)).

---

## 6. Bộ Câu hỏi & Câu trả lời Vấn đáp trước Giảng viên

> [!TIP]
> Bạn có thể dùng trực tiếp 4 câu trả lời ngắn gọn, đúng thuật ngữ dưới đây khi báo cáo với Thầy.

### Câu 1: *"Em dùng model nào để gợi ý món ăn? Tập dữ liệu tên gì và thu thập ở đâu?"*
- **Trả lời:**
  - Về **mô hình**, em phát biểu bài toán gợi ý dưới dạng **Phân lớp nhị phân có giám sát (Supervised Binary Classification)** dự đoán xác suất khách đặt món $P(\text{dat\_mon}=1)$. Em huấn luyện và so sánh 3 thuật toán trong `scikit-learn`: **Logistic Regression**, **Random Forest** và **HistGradientBoosting** (Gradient Boosted Decision Trees dạng Histogram, tương tự LightGBM). Trên tập Test độc lập, **HistGradientBoosting** đạt kết quả tốt nhất (`ROC-AUC = 0.7417`, `PR-AUC = 0.7140`, `NDCG@5 = 0.3874`), nên được chọn đóng gói vào `dish_classifier_bundle.joblib`.
  - Về **dữ liệu**, do web nhà hàng mới triển khai chưa có hàng chục nghìn lượt đặt thật, em sử dụng bộ dữ liệu mô phỏng có kiểm soát khớp với 33 món thực tế trong SQL Server của quán, gồm: `mon_an_features.csv` (33 món, 11 thuộc tính có cột khẩu phần) và `tuong_tac_nguoi_dung.csv` (**17.221 dòng tương tác** `xem` / `them_gio` / `dat_mon` / `danh_gia` của **300 khách hàng** qua **816 phiên ghé quán**).

### Câu 2: *"Em có dùng Gemini API, vậy model em tự train nằm ở đâu hay chỉ gọi API của Google?"*
- **Trả lời:** Hai phần tách biệt hoàn toàn ạ:
  1. **Model phân lớp `HistGradientBoosting` là model em tự train 100%** trên 5.195 mẫu của tập `train.csv` để học quy luật khẩu vị khách hàng và chấm xác suất đặt món cho toàn bộ 33 món ăn.
  2. **Gemini API chỉ đóng vai trò thông dịch ngôn ngữ trong Chatbot** ở 2 bước: `Parser` (chuyển câu tiếng Việt tự nhiên thành JSON) và `Responder` (viết câu trả lời lịch sự). Còn bước quyết định chọn món nào, chấm điểm ưu tiên ra sao, tính mấy đĩa cho đủ bàn 6 người và cộng tổng bao nhiêu tiền nằm ở module `Selector` bằng **code Python + xác suất của Model phân lớp em tự train**. Ngay cả khi tắt Internet không gọi được Gemini, model gợi ý và bộ fallback của Chatbot vẫn chạy độc lập và ra đúng thực đơn.

### Câu 3: *"Làm sao em đảm bảo quá trình train không bị rò rỉ dữ liệu (Data Leakage)?"*
- **Trả lời:** Em áp dụng 4 chốt chặn chống rò rỉ dữ liệu trong code:
  1. **Chia Train / Val / Test (64% / 16% / 20%) theo `session_id`**, không chia theo dòng lẻ, đảm bảo một lượt ghé quán không bao giờ vừa nằm ở Train vừa nằm ở Test.
  2. **Không sử dụng cột nhãn ẩn `kieu_khach_goc`** trong file `nguoi_dung_mo_phong.csv` làm đặc trưng đầu vào.
  3. **Thống kê độ phổ biến và điểm sao của món ăn** chỉ tính duy nhất trên `train.csv`.
  4. **Đặc trưng lịch sử gu của khách** tại phiên $s$ (thời điểm $t_s$) chỉ được tổng hợp từ các đơn đặt ở những phiên xảy ra **trước đó** ($t < t_s$), tuyệt đối không gộp hành vi của phiên hiện tại vào vector đặc trưng.

### Câu 4: *"Tại sao không đo mỗi Accuracy mà phải đo cả ROC-AUC, PR-AUC, F1 và Precision@K, NDCG@K?"*
- **Trả lời:** Vì bài toán có hai góc nhìn bổ trợ nhau:
  - Ở góc độ **phân lớp nhị phân** (`y=1` chiếm ~45%, `y=0` chiếm ~55%), chỉ nhìn Accuracy sẽ phụ thuộc vào một ngưỡng cắt cố định; dùng **ROC-AUC (`0.7417`)** và **PR-AUC (`0.7140`)** đánh giá được chất lượng phân tách xác suất trên mọi ngưỡng, còn **F1 (`0.6859`)** cân bằng giữa Precision và Recall.
  - Ở góc độ **hệ thống gợi ý thực tế trên giao diện web**, người dùng chỉ nhìn thấy 3–5 món đầu tiên hệ thống đưa ra, nên bắt buộc phải đo các thước đo xếp hạng **Precision@K, Recall@K và đặc biệt là NDCG@K** (`NDCG@5 = 0.3874`, vượt +41,2% so với gợi ý món phổ biến) để kiểm chứng món khách thực sự đặt có được đẩy lên đúng các vị trí đầu bảng hay không.
