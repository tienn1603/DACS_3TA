# Huong dan chay tren Kaggle (PhoBERT - phan loai cam xuc review do an 3TA)

Nguon du lieu that: `guutran/vietnamese-sentiment-analysis-food-reviews`
- `vsa_food_rv_train.csv`: 22.847 dong, cot `Comment` (review tieng Viet) va `Rating` (0 = tieu cuc, 1 = tich cuc)
- Da dong goi san `data/kaggle_food_reviews.zip` trong `kaggle_upload.zip`, khong can tai lai.

Cach chay:
1. Vao https://www.kaggle.com/code -> New Notebook -> chon GPU T4 x2.
2. Upload `kaggle_upload.zip`, hoac Add Data va giai nen vao thu muc lam viec.
3. Cell dau: `!pip -q install torch transformers scikit-learn pandas`
4. Chay `!python train_phobert.py` hoac mo `notebooks/train_phobert.ipynb` -> Run All.
5. Ket qua luu trong `output/`: `best_model.pt`, `training_history.json`, `test_metrics.json`.

Moi epoch in: `acc`, `auc`, `recall`, `ba`, `ba_val` (Balanced Accuracy tren tap val).
Chia du lieu 8:2 (stratify theo nhan), lay 20% cua tap train lam validation.
