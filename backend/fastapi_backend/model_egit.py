import pandas as pd
from pymongo import MongoClient
from sklearn.model_selection import LeaveOneOut, cross_val_predict
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
import joblib
import os
import numpy as np
from dotenv import load_dotenv

from sklearn.linear_model import LinearRegression
from sklearn.svm import SVR
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.ensemble import HistGradientBoostingRegressor

load_dotenv()

print("Yapay Zeka Modelleri MongoDB Verileriyle Eğitiliyor...\n")

# 1. VERİYİ ÇEKME
MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = os.getenv("DB_NAME")
COLLECTION_NAME = os.getenv("COLLECTION_NAME")

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
col = db[COLLECTION_NAME]

data = list(col.find({}, {"_id": 0, "kisi_basi_m2": 1, "nufus": 1, "pm25_degeri": 1}))
df = pd.DataFrame(data)

print(f"✅ MongoDB'den {len(df)} ilçe verisi çekildi.")
print(f"\n📊 Veri özeti:")
print(df.describe())
print(f"\n📋 Eksik değer:")
print(df.isnull().sum())

# Eksik varsa temizle
df = df.dropna()
print(f"\n✅ Temizleme sonrası: {len(df)} ilçe")

# 2. DEĞİŞKENLER
X = df[['kisi_basi_m2', 'nufus']]
y = df['pm25_degeri']

# 3. MODELLER
# Monotonic constraints:
# kisi_basi_m2 → -1 (yeşil alan artarsa PM2.5 düşmeli)
# nufus        → +1 (nüfus artarsa PM2.5 artmalı)
modeller = {
    "Linear Regression":    LinearRegression(),
    "Support Vector (SVR)": SVR(),
    "Gradient Boosting":    GradientBoostingRegressor(random_state=42),
    "Random Forest":        RandomForestRegressor(n_estimators=100, random_state=42),
    "Mantıksal AI (HistGB)": HistGradientBoostingRegressor(
        monotonic_cst=[-1, 1],
        min_samples_leaf=2,
        random_state=42
    )
}

# 4. LOOCV DEĞERLENDİRME
# 39 ilçe gibi küçük veri setlerinde train/test split yerine
# LOOCV kullanmak istatistiksel olarak daha doğrudur.
loo = LeaveOneOut()

print(f"\n{'Algoritma Adı':<25} | {'LOO-MSE':<8} | {'LOO-RMSE':<8} | {'LOO-MAE':<8} | {'LOO-R²':<8}")
print("-" * 75)

sonuclar = {}

for isim, model in modeller.items():
    tahminler = cross_val_predict(model, X, y, cv=loo)

    mse  = mean_squared_error(y, tahminler)
    rmse = np.sqrt(mse)
    mae  = mean_absolute_error(y, tahminler)
    r2   = r2_score(y, tahminler)

    sonuclar[isim] = {'mse': mse, 'rmse': rmse, 'mae': mae, 'r2': r2}
    print(f"{isim:<25} | {mse:<8.2f} | {rmse:<8.2f} | {mae:<8.2f} | {r2:<8.2f}")

print("-" * 75)

# 5. SONUÇLARI GÖSTER
en_iyi = max(sonuclar, key=lambda x: sonuclar[x]['r2'])
print(f"\n🏆 En yüksek R² skoru: {en_iyi} (R²={sonuclar[en_iyi]['r2']:.3f})")
print(f"📌 Seçilen model: Mantıksal AI (HistGB)")
print(f"   R²={sonuclar['Mantıksal AI (HistGB)']['r2']:.3f} | "
      f"RMSE={sonuclar['Mantıksal AI (HistGB)']['rmse']:.3f} | "
      f"MAE={sonuclar['Mantıksal AI (HistGB)']['mae']:.3f}")
print(f"\nSeçim gerekçesi: Monotonik kısıtlar sayesinde model fiziksel")
print(f"gerçekliğe uygundur — yeşil alan artarsa PM2.5 düşer, nüfus artarsa PM2.5 artar.")

# 6. FİNAL MODELİ TÜM VERİYLE EĞİT VE KAYDET
secilen_model = modeller["Mantıksal AI (HistGB)"]
secilen_model.fit(X, y)

joblib.dump(secilen_model, "cevre_tahmin_modeli.pkl")
print("\n✅ Model kaydedildi: cevre_tahmin_modeli.pkl")

# 7. SENARYO TESTİ
print("\n🔮 Senaryo Analizi (Model Davranış Kontrolü):")
print(f"{'Senaryo':<30} | {'Nüfus':<10} | {'Yeşil Alan':<12} | {'Tahmini PM2.5'}")
print("-" * 70)

senaryolar = [
    ("Az yeşil, çok nüfus",   500000, 1.0),
    ("Mevcut Fatih",           354000, 9.35),
    ("Orta düzey",             200000, 10.0),
    ("Çok yeşil, az nüfus",    50000,  30.0),
]

for ad, nufus, yesil in senaryolar:
    # Uyarıyı önlemek için Pandas DataFrame kullanımı:
    tahmin_df = pd.DataFrame([[yesil, nufus]], columns=['kisi_basi_m2', 'nufus'])
    tahmin = secilen_model.predict(tahmin_df)[0]
    print(f"{ad:<30} | {nufus:<10} | {yesil:<12} | {tahmin:.2f}")