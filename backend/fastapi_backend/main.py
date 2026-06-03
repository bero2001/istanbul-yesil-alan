from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pymongo import MongoClient
from dotenv import load_dotenv
from models import IlceVerisi
import pandas as pd
import os
import joblib

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = os.getenv("DB_NAME")
COLLECTION_NAME = os.getenv("COLLECTION_NAME")

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
collection = db[COLLECTION_NAME]

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------
# MODELLERİ YÜKLE  (artık sözlük: {"pm10": model, "no2": model})
# ---------------------------------------------------------
try:
    modeller = joblib.load("cevre_tahmin_modeli.pkl")
    if not isinstance(modeller, dict):
        # eski tek-model formatı yüklenirse uyar
        print("UYARI: pkl tek model içeriyor; model_egit.py'yi yeni sürümle tekrar çalıştırın.")
        modeller = None
    else:
        print(f"Modeller yüklendi: {list(modeller.keys())}")
except FileNotFoundError:
    print("UYARI: 'cevre_tahmin_modeli.pkl' bulunamadı. Önce model_egit.py çalıştırın.")
    modeller = None

# Frontend'den gelecek tahmin isteği
class TahminIstegi(BaseModel):
    nufus: int
    kisi_basi_m2: float

# ---------------------------------------------------------
# MEVCUT UÇLAR
# ---------------------------------------------------------
@app.get("/ilceler/{ilce_adi}", response_model=IlceVerisi)
def get_ilce_verisi(ilce_adi: str):
    try:
        veri = collection.find_one({"ilce": ilce_adi})
        if not veri:
            raise HTTPException(status_code=404, detail="İlçe verisi bulunamadı")
        veri.pop("_id", None)
        return IlceVerisi(**veri)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Hata: {e}")

@app.get("/yesil_alanlar/{ilce_adi}")
def get_yesil_alanlar(ilce_adi: str):
    eslesme = db["ilce_yesil_eslesme"].find_one({"ilce": ilce_adi})
    if not eslesme:
        raise HTTPException(status_code=404, detail="İlçe bulunamadı")
    return eslesme.get("yesil_alan_geojson", {"type": "FeatureCollection", "features": []})

# ---------------------------------------------------------
# TAHMİN UCU — tek çağrıda PM10 + NO2
# ---------------------------------------------------------
@app.post("/api/tahmin-et")
def yeni_hava_kalitesi_hesapla(istek: TahminIstegi):
    if modeller is None:
        raise HTTPException(status_code=500, detail="Modeller sunucuda yüklü değil.")

    # DİKKAT: eğitimdeki kolon sırası ['kisi_basi_m2', 'nufus'].
    # Uyarı önlemek için DataFrame ile veriyoruz.
    girdi = pd.DataFrame([[istek.kisi_basi_m2, istek.nufus]],
                         columns=["kisi_basi_m2", "nufus"])

    tahmin = {kod: round(float(model.predict(girdi)[0]), 2)
              for kod, model in modeller.items()}

    return {
        "mesaj": "Tahmin başarılı",
        "tahmin": tahmin,          # {"pm10": .., "no2": ..}
    }