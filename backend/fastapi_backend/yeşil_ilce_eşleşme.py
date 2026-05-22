from pymongo import MongoClient
from bson import ObjectId
from dotenv import load_dotenv
import os
import geopandas as gpd
from pymongo import MongoClient
import pandas as pd
import json
from dotenv import load_dotenv
import os

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = os.getenv("DB_NAME")

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
eslesme_koleksiyonu = db["ilce_yesil_eslesme"] # Eksik olan tablomuz

print("GeoJSON dosyaları okunuyor, lütfen bekleyin...")
gdf_ilce = gpd.read_file("Configs/ilce_geojson.json")
gdf_yesil = gpd.read_file("Configs/yesil_alanlar.geojson")

# İlçe adlarını çıkaralım (Senin kodundaki mantığın aynısı)
with open("Configs/ilce_geojson.json", encoding="utf-8") as f:
    raw_geojson = json.load(f)

ilce_adlari = []
for feat in raw_geojson["features"]:
    props = feat.get("properties", {})
    town = props.get("address", {}).get("town")
    if not town:
        town = props.get("Town")
    ilce_adlari.append(town)

gdf_ilce["ilce"] = ilce_adlari

# DİKKAT: Haritada çizim yapacağımız için koordinatları standart Enlem/Boylam (4326) yapıyoruz
gdf_ilce = gdf_ilce.to_crs(epsg=4326)
gdf_yesil = gdf_yesil.to_crs(epsg=4326)

# Hatalı/Bozuk geometrileri düzeltme (Senin harika taktiğin)
gdf_ilce["geometry"] = gdf_ilce.geometry.buffer(0)
gdf_yesil["geometry"] = gdf_yesil.geometry.buffer(0)

# Veritabanını yeni veriler için temizleyelim
eslesme_koleksiyonu.delete_many({})
print("Eski kayıtlar temizlendi. Kesişimler hesaplanıyor, bu işlem birkaç saniye sürebilir...\n")

for index, ilce in gdf_ilce.iterrows():
    ilce_adi = ilce["ilce"]
    if pd.isna(ilce_adi): continue
    
    try:
        # İŞTE SİHİRLİ KISIM: gpd.clip()
        # Yeşil alanları tam ilçe sınırlarına göre makasla kesiyoruz (Taşmaları önler)
        ilce_yesilleri = gpd.clip(gdf_yesil, ilce.geometry)
        
        if not ilce_yesilleri.empty:
            # Kestiğimiz parçaları MapLibre'nin anlayacağı GeoJSON formatına çeviriyoruz
            geojson_str = ilce_yesilleri.to_json()
            feature_collection = json.loads(geojson_str)
            
            eslesme_koleksiyonu.insert_one({
                "ilce": ilce_adi,
                "yesil_alan_geojson": feature_collection
            })
            print(f" [BAŞARILI] {ilce_adi} makaslandı ve harita verisi eklendi. ({len(ilce_yesilleri)} parça)")
        else:
            eslesme_koleksiyonu.insert_one({
                "ilce": ilce_adi,
                "yesil_alan_geojson": {"type": "FeatureCollection", "features": []}
            })
            print(f" [BİLGİ] {ilce_adi} için yeşil alan bulunamadı.")
            
    except Exception as e:
        print(f" [HATA] {ilce_adi} işlenirken sorun çıktı: {e}")

print("\n MUHTEŞEM! ilce_yesil_eslesme tablosu haritaya gönderilmek üzere baştan yaratıldı!")

load_dotenv()


MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = os.getenv("DB_NAME")


client = MongoClient(MONGO_URI)
db = client[DB_NAME]


eslesme_koleksiyonu = db["ilce_yesil_eslesme"]
yesil_koleksiyonu = db["yesil_alanlar"]


for ilce_doc in eslesme_koleksiyonu.find():
    yesil_ids = ilce_doc.get("yesil_alan_ids", [])
    if not yesil_ids:
        continue

    object_ids = [ObjectId(oid) if isinstance(oid, str) else oid for oid in yesil_ids]
    yesil_alanlar = yesil_koleksiyonu.find({"_id": {"$in": object_ids}})

    features = []
    for alan in yesil_alanlar:
        alan.pop("_id", None)  
        features.append(alan)

    feature_collection = {
        "type": "FeatureCollection",
        "features": features
    }

    eslesme_koleksiyonu.update_one(
        {"_id": ilce_doc["_id"]},
        {"$set": {"yesil_alan_geojson": feature_collection}}
    )

print(" Tüm ilçelere yesil_alan_geojson alanı eklendi.")