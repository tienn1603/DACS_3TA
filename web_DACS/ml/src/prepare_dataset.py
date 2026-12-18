"""
Bước chuẩn bị dữ liệu & chia tập Train / Val / Test (64% / 16% / 20%) theo session_id.
Nguyên tắc bắt buộc:
1. Chia theo session_id (KHÔNG chia theo dòng) để toàn bộ hành vi trong cùng 1 lượt ghé
   nằm trọn trong một tập, chống rò rỉ dữ liệu (data leakage).
2. Cố định SEED = 42 để kết quả tái lập được 100% khi báo cáo đồ án.
3. Không đụng tới nguoi_dung_mo_phong.csv (kieu_khach_goc) khi tạo dữ liệu huấn luyện.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split

SEED = 42
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def main() -> None:
    interactions_path = DATA_DIR / "tuong_tac_nguoi_dung.csv"
    menu_path = DATA_DIR / "mon_an_features.csv"

    df = pd.read_csv(interactions_path)
    menu = pd.read_csv(menu_path)

    all_sessions = sorted(df["session_id"].unique())
    train_val_sess, test_sess = train_test_split(
        all_sessions, test_size=0.20, random_state=SEED
    )
    train_sess, val_sess = train_test_split(
        train_val_sess, test_size=0.20, random_state=SEED
    )

    train_set = set(train_sess)
    val_set = set(val_sess)
    test_set = set(test_sess)

    assert len(train_set & val_set) == 0, "Rò rỉ session giữa train và val!"
    assert len(train_set & test_set) == 0, "Rò rỉ session giữa train và test!"
    assert len(val_set & test_set) == 0, "Rò rỉ session giữa val và test!"

    train_df = df[df["session_id"].isin(train_set)].copy()
    val_df = df[df["session_id"].isin(val_set)].copy()
    test_df = df[df["session_id"].isin(test_set)].copy()

    train_df.to_csv(DATA_DIR / "train.csv", index=False)
    val_df.to_csv(DATA_DIR / "val.csv", index=False)
    test_df.to_csv(DATA_DIR / "test.csv", index=False)

    train_users = set(train_df["user_id"].unique())
    test_users = set(test_df["user_id"].unique())
    cold_start_test_users = test_users - train_users

    print(f"Tổng thực đơn: {len(menu)} món | Khẩu phần min={menu['khau_phan'].min()}, max={menu['khau_phan'].max()}")
    print(f"Tổng tương tác: {len(df):,} dòng | {len(all_sessions)} sessions | {df['user_id'].nunique()} users")
    print(
        f"  - Train: {len(train_sess)} sessions ({len(train_sess)/len(all_sessions):.1%}), "
        f"{len(train_df):,} dòng, {train_df['user_id'].nunique()} users"
    )
    print(
        f"  - Val  : {len(val_sess)} sessions ({len(val_sess)/len(all_sessions):.1%}), "
        f"{len(val_df):,} dòng, {val_df['user_id'].nunique()} users"
    )
    print(
        f"  - Test : {len(test_sess)} sessions ({len(test_sess)/len(all_sessions):.1%}), "
        f"{len(test_df):,} dòng, {test_df['user_id'].nunique()} users "
        f"(trong đó {len(cold_start_test_users)} users chưa xuất hiện ở train -> đánh giá cold-start)"
    )

    # Kiểm tra tỷ lệ nhãn dương (dat_mon = 1) trên đơn vị mẫu (session_id, mon_an_id)
    for name, part in [("Train", train_df), ("Val", val_df), ("Test", test_df)]:
        pairs = (
            part.assign(is_order=(part["hanh_dong"] == "dat_mon").astype(int))
            .groupby(["session_id", "mon_an_id"], as_index=False)["is_order"]
            .max()
        )
        pos = int(pairs["is_order"].sum())
        total = len(pairs)
        print(f"  - Mẫu (session, món) {name:5s}: {total:,} cặp | Đặt món (y=1): {pos:,} ({pos/total:.1%})")


if __name__ == "__main__":
    main()
