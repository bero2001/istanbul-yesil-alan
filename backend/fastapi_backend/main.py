from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel  # YENİ: Gelen tahmin verisini doğrulamak için
from pymongo import MongoClient
from bson import ObjectId
from dotenv import load_dotenv
from models import IlceVerisi, TahminIstegi
import os
import joblib  # YENİ: Eğittiğimiz modeli yüklemek için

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
# YAPAY ZEKA MODELİNİ YÜKLEME KISMI
# ---------------------------------------------------------
try:
    # Eğittiğimiz "beyni" uygulama başlarken hafızaya alıyoruz
    model = joblib.load("cevre_tahmin_modeli.pkl")
    print("Yapay Zeka Modeli (Random Forest) başarıyla yüklendi!")
except FileNotFoundError:
    print("UYARI: 'cevre_tahmin_modeli.pkl' bulunamadı. Lütfen model_egit.py dosyasını çalıştırdığınızdan emin olun.")
    model = None

# Frontend'den gelecek tahmin isteğinin şablonu
class TahminIstegi(BaseModel):
    nufus: int
    kisi_basi_m2: float

# ---------------------------------------------------------
# MEVCUT UÇLAR (ENDPOINTS)
# ---------------------------------------------------------
@app.get("/ilceler/{ilce_adi}", response_model=IlceVerisi)
def get_ilce_verisi(ilce_adi: str):
    try:
        veri = collection.find_one({"ilce": ilce_adi})
        if not veri:
            raise HTTPException(status_code=404, detail="İlçe verisi bulunamadı")
        veri.pop("_id", None)  # ObjectId JSON ile uyumlu değil
        return IlceVerisi(**veri)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Hata: {e}")

@app.get("/yesil_alanlar/{ilce_adi}")
def get_yesil_alanlar(ilce_adi: str):
    eslesme = db["ilce_yesil_eslesme"].find_one({"ilce": ilce_adi})
    if not eslesme:
        raise HTTPException(status_code=404, detail="İlçe bulunamadı")

    return eslesme.get("yesil_alan_geojson", {
        "type": "FeatureCollection",
        "features": []
    })

# ---------------------------------------------------------
# YENİ: MAKİNE ÖĞRENMESİ TAHMİN UCU (ENDPOINT)
# ---------------------------------------------------------
@app.post("/api/tahmin-et")
def yeni_hava_kalitesi_hesapla(istek: TahminIstegi):
    if model is None:
        raise HTTPException(status_code=500, detail="Model sunucuda yüklü değil.")
    
    # Modelin içine değerleri yolluyoruz. 
    # DİKKAT: Eğitirken önce kisi_basi_m2, sonra nufus vermiştik. Sıralama hayati önem taşır!
    tahmin = model.predict([[istek.kisi_basi_m2, istek.nufus]])
    
    return {
        "mesaj": "Tahmin başarılı",
        "yeni_pm25_degeri": round(tahmin[0], 2)
    }