"""
model_egit.py  (güncel sürüm — PM10 + NO2)
------------------------------------------
Her kirletici için ayrı model eğitir ve TEK bir .pkl içine sözlük olarak kaydeder:
    cevre_tahmin_modeli.pkl  ->  {"pm10": <model>, "no2": <model>}

İKİ KATMANLI YAKLAŞIM (tez için kritik):
  1) DÜRÜST BULGU: kısıtsız korelasyon (Pearson/Spearman) + doğrusal regresyon
     katsayısı. Yeşil alanın kirlilikle gerçek ilişkisi budur. Teze bu yazılır.
  2) ETKİLEŞİMLİ ARAÇ: monotonik kısıtlı HistGB. Slider'da tutarlı davranış için.
     Bu bir karar-destek aracıdır, nedensellik kanıtı DEĞİLDİR.

LOOCV R²'nin düşük/negatif çıkması beklenir ve dürüstçe raporlanır:
39 ilçelik kesitsel veride hava kalitesi yalnızca yeşil alan + nüfusla açıklanamaz.
"""

import pandas as pd
import numpy as np
import joblib
import os
from dotenv import load_dotenv
from pymongo import MongoClient
from scipy.stats import pearsonr, spearmanr

from sklearn.model_selection import LeaveOneOut, cross_val_predict
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from sklearn.linear_model import LinearRegression
from sklearn.svm import SVR
from sklearn.ensemble import (GradientBoostingRegressor, RandomForestRegressor,
                              HistGradientBoostingRegressor)

load_dotenv()
MONGO_URI       = os.getenv("MONGO_URI")
DB_NAME         = os.getenv("DB_NAME")
COLLECTION_NAME = os.getenv("COLLECTION_NAME")

# kod -> MongoDB kolon adı
HEDEFLER = {"pm10": "pm10_yillik", "no2": "no2_yillik"}
OZELLIKLER = ["kisi_basi_m2", "nufus"]

# Monotonik kısıt: kisi_basi_m2 -> -1 (yeşil artarsa kirlilik düşsün),
#                  nufus        -> +1 (nüfus artarsa kirlilik artsın)
def model_seti():
    """Her hedef için TAZE model örnekleri (fit ayrı ayrı olacak)."""
    return {
        "Linear Regression":     LinearRegression(),
        "Support Vector (SVR)":  SVR(),
        "Gradient Boosting":     GradientBoostingRegressor(random_state=42),
        "Random Forest":         RandomForestRegressor(n_estimators=100, random_state=42),
        "Mantıksal AI (HistGB)": HistGradientBoostingRegressor(
            monotonic_cst=[-1, 1], min_samples_leaf=2, random_state=42),
    }

# 1. VERİ
client = MongoClient(MONGO_URI)
col = client[DB_NAME][COLLECTION_NAME]
data = list(col.find({}, {"_id": 0, "ilce": 1, "kisi_basi_m2": 1,
                          "nufus": 1, "pm10_yillik": 1, "no2_yillik": 1}))
df = pd.DataFrame(data).dropna(subset=OZELLIKLER)
print(f"MongoDB'den {len(df)} ilçe çekildi.\n")

loo = LeaveOneOut()
final_modeller = {}

for kod, kolon in HEDEFLER.items():
    sub = df.dropna(subset=[kolon])
    X = sub[OZELLIKLER]
    y = sub[kolon]

    print("=" * 78)
    print(f"HEDEF: {kod.upper()}  ({len(sub)} ilçe)")
    print("=" * 78)

    # --- 1) DÜRÜST BULGU: kısıtsız ilişki (teze bu gider) ---
    r_p, p_p = pearsonr(sub["kisi_basi_m2"], y)
    r_s, _   = spearmanr(sub["kisi_basi_m2"], y)
    lr = LinearRegression().fit(X, y)
    print("KISITSIZ İLİŞKİ (bilimsel bulgu):")
    print(f"  Kişi başı yeşil alan ↔ {kod}:  Pearson r={r_p:.3f} (p={p_p:.3f}) | Spearman={r_s:.3f}")
    print(f"  Doğrusal regresyon katsayıları: yeşil={lr.coef_[0]:.4f}, nüfus={lr.coef_[1]:.2e}")
    print(f"  Yorum: 1 m²/kişi yeşil alan artışı ≈ {lr.coef_[0]:.3f} birim {kod} değişimi (kontrolsüz)\n")

    # --- LOOCV karşılaştırma (dürüst öngörü gücü) ---
    print(f"  {'Algoritma':<24} | {'RMSE':<7} | {'MAE':<7} | {'R²':<7}")
    print("  " + "-" * 56)
    for isim, model in model_seti().items():
        try:
            tahmin = cross_val_predict(model, X, y, cv=loo)
            rmse = np.sqrt(mean_squared_error(y, tahmin))
            mae  = mean_absolute_error(y, tahmin)
            r2   = r2_score(y, tahmin)
            print(f"  {isim:<24} | {rmse:<7.2f} | {mae:<7.2f} | {r2:<7.2f}")
        except Exception as e:
            print(f"  {isim:<24} | hata: {e}")
    print("  " + "-" * 56)
    print("  NOT: R² düşük/negatif ise model ortalamadan iyi tahmin edemiyor demektir;")
    print("  bu, hava kalitesinin yeşil+nüfus dışı etkenlerle (trafik, sanayi, meteoroloji)")
    print("  belirlendiğini gösteren dürüst bir bulgudur.\n")

    # --- 2) ETKİLEŞİMLİ ARAÇ: monotonik final model ---
    final = model_seti()["Mantıksal AI (HistGB)"].fit(X, y)
    final_modeller[kod] = final

    # senaryo davranış kontrolü
    print("  Senaryo (slider davranışı):")
    senaryolar = [("Az yeşil/çok nüfus", 500000, 1.0),
                  ("Mevcut Fatih",       354000, 9.35),
                  ("Çok yeşil/az nüfus", 50000, 30.0)]
    for ad, nufus, yesil in senaryolar:
        t = final.predict(pd.DataFrame([[yesil, nufus]], columns=OZELLIKLER))[0]
        print(f"    {ad:<22} nüfus={nufus:<7} yeşil={yesil:<5} -> tahmini {kod}={t:.1f}")
    print()

# 3. KAYDET (tek dosya, sözlük)
joblib.dump(final_modeller, "cevre_tahmin_modeli.pkl")
print("=" * 78)
print("✅ Model kaydedildi: cevre_tahmin_modeli.pkl  ->  {'pm10': ..., 'no2': ...}")
print("Bu dosya etkileşimli tahmin (slider) içindir. Teze KISITSIZ İLİŞKİ değerleri yazılır.")