"""
hesapla_ve_kaydet.py  (güncel sürüm)
------------------------------------
1) İlçe başına yeşil alan kesişimi + kişi başı m² (eski mantıkla aynı)
2) Hava kalitesi: OpenWeather YERİNE istasyon_zamansal.json'dan
   KİRLETİCİ-BAZLI en yakın istasyon eşleştirmesi (PM10 ve NO2 ayrı havuz)
3) Sonuçları MongoDB'ye yazar.

Önce zamansal_veri_cek.py çalıştırılmış ve Configs/istasyon_zamansal.json
üretilmiş olmalı.
"""

import geopandas as gpd
from pymongo import MongoClient
import pandas as pd
import json
from shapely import wkt
from dotenv import load_dotenv
import os

load_dotenv()
MONGO_URI       = os.getenv("MONGO_URI")
DB_NAME         = os.getenv("DB_NAME")
COLLECTION_NAME = os.getenv("COLLECTION_NAME")

# --- QA ayarları ---
TAMLIK_ESIK        = 0.70            # bir istasyonun "kaynak" olması için min veri tamlığı
HARIC_ISTASYONLAR  = {"Mobil"}       # gezici istasyon: sabit konum temsil etmiyor → eşleştirmeye girmesin

ilce_nufus = {
    "Adalar": 16979, "Arnavutköy": 344868, "Ataşehir": 414866, "Avcılar": 440934,
    "Bağcılar": 713594, "Bahçelievler": 560086, "Bakırköy": 219893, "Başakşehir": 520467,
    "Bayrampaşa": 268303, "Beşiktaş": 167264, "Beykoz": 245440, "Beylikdüzü": 415290,
    "Beyoğlu": 216688, "Büyükçekmece": 280528, "Çatalca": 80399, "Çekmeköy": 306739,
    "Esenler": 423625, "Esenyurt": 988369, "Eyüpsultan": 420706, "Fatih": 354472,
    "Gaziosmanpaşa": 479931, "Güngören": 264831, "Kadıköy": 462189, "Kağıthane": 444820,
    "Kartal": 475859, "Küçükçekmece": 789033, "Maltepe": 524921, "Pendik": 749356,
    "Sancaktepe": 502077, "Sarıyer": 342582, "Şile": 48936, "Silivri": 232156,
    "Şişli": 263063, "Sultanbeyli": 369193, "Sultangazi": 532601, "Tuzla": 301400,
    "Ümraniye": 727819, "Üsküdar": 512981, "Zeytinburnu": 278344,
}

# ===========================================================================
# 1) YEŞİL ALAN / NÜFUS / KİŞİ BAŞI  (eski mantıkla aynı)
# ===========================================================================
gdf_ilce  = gpd.read_file("Configs/ilce_geojson.json")
gdf_yesil = gpd.read_file("Configs/yesil_alanlar.geojson")

with open("Configs/ilce_geojson.json", encoding="utf-8") as f:
    raw = json.load(f)
ilce_adlari = []
for feat in raw["features"]:
    props = feat.get("properties", {})
    town = props.get("address", {}).get("town") or props.get("Town")
    ilce_adlari.append(town)
gdf_ilce["ilce"] = ilce_adlari
gdf_ilce = gdf_ilce[gdf_ilce["ilce"].isin(ilce_nufus.keys())]

# metrik sisteme geç (mesafe ve alan metre cinsinden olsun)
gdf_ilce  = gdf_ilce.to_crs(epsg=3857)
gdf_yesil = gdf_yesil.to_crs(epsg=3857)
gdf_ilce["geometry"]  = gdf_ilce.geometry.buffer(0)
gdf_yesil["geometry"] = gdf_yesil.geometry.buffer(0)

print("Yeşil alan kesişimleri hesaplanıyor...")
kesisimler = []
for _, ilce in gdf_ilce.iterrows():
    for _, yesil in gdf_yesil.iterrows():
        try:
            if ilce.geometry.intersects(yesil.geometry):
                inter = ilce.geometry.intersection(yesil.geometry)
                if not inter.is_empty:
                    kesisimler.append({"ilce": ilce["ilce"], "yesil_alan_m2": inter.area})
        except Exception:
            continue

summary = pd.DataFrame(kesisimler).groupby("ilce", as_index=False)["yesil_alan_m2"].sum()
summary["nufus"]        = summary["ilce"].map(ilce_nufus)
summary["kisi_basi_m2"] = summary["yesil_alan_m2"] / summary["nufus"]

# ===========================================================================
# 2) HAVA KALİTESİ — kirletici-bazlı en yakın istasyon
# ===========================================================================
with open("Configs/istasyon_zamansal.json", encoding="utf-8") as f:
    istasyonlar = json.load(f)

rows = []
for s in istasyonlar:
    if s["ad"] in HARIC_ISTASYONLAR:
        continue
    o = s["olcumler"]
    def ok(kirletici):
        v = o[kirletici]
        return bool(v["olculuyor"]) and (v["tamlik"] or 0) >= TAMLIK_ESIK
    rows.append({
        "ad": s["ad"],
        "geometry": wkt.loads(s["location"]),          # POINT (lon lat)
        "pm10_yillik": o["pm10"]["yillik_ort"], "pm10_kis": o["pm10"]["kis_ort"], "pm10_ok": ok("pm10"),
        "no2_yillik":  o["no2"]["yillik_ort"],  "no2_kis":  o["no2"]["kis_ort"],  "no2_ok":  ok("no2"),
    })

ist_gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326").to_crs(epsg=3857)

def en_yakin(ilceler, istasyonlar_gdf, kirletici):
    """Her ilçeyi, o kirleticiyi geçerli ölçen EN YAKIN istasyona bağlar."""
    havuz = istasyonlar_gdf[istasyonlar_gdf[f"{kirletici}_ok"]].copy()
    havuz = havuz[["ad", f"{kirletici}_yillik", f"{kirletici}_kis", "geometry"]] \
        .rename(columns={"ad": f"{kirletici}_istasyon"})
    j = gpd.sjoin_nearest(
        ilceler[["ilce", "geometry"]], havuz,
        how="left", distance_col=f"{kirletici}_uzaklik_m"
    ).drop_duplicates(subset="ilce")
    return j[["ilce", f"{kirletici}_istasyon", f"{kirletici}_yillik",
              f"{kirletici}_kis", f"{kirletici}_uzaklik_m"]]

pm10_map = en_yakin(gdf_ilce, ist_gdf, "pm10")
no2_map  = en_yakin(gdf_ilce, ist_gdf, "no2")

summary = summary.merge(pm10_map, on="ilce", how="left").merge(no2_map, on="ilce", how="left")

# mesafeyi km'ye çevir (uzak = düşük güven göstergesi)
for k in ["pm10", "no2"]:
    summary[f"{k}_uzaklik_km"] = (summary[f"{k}_uzaklik_m"] / 1000).round(1)
    summary.drop(columns=[f"{k}_uzaklik_m"], inplace=True)
    summary[f"{k}_yillik"] = summary[f"{k}_yillik"].round(2)
    summary[f"{k}_kis"]    = summary[f"{k}_kis"].round(2)

# ===========================================================================
# 3) MongoDB'ye yaz
# ===========================================================================
print("\nÖrnek sonuç:")
print(summary[["ilce", "kisi_basi_m2", "pm10_yillik", "pm10_istasyon",
               "pm10_uzaklik_km", "no2_yillik", "no2_istasyon", "no2_uzaklik_km"]]
      .round(2).to_string(index=False))

try:
    client = MongoClient(MONGO_URI)
    col = client[DB_NAME][COLLECTION_NAME]
    col.delete_many({})
    col.insert_many(summary.to_dict(orient="records"))
    print(f"\n✅ {len(summary)} ilçe MongoDB'ye yazıldı (pm10 + no2, yıllık + kış).")
except Exception as e:
    print(f"\nMongoDB hatası: {e}")

# uzak istasyona bağlanan (>15 km) düşük güvenli ilçeleri uyar
for k in ["pm10", "no2"]:
    uzak = summary[summary[f"{k}_uzaklik_km"] > 15]
    if not uzak.empty:
        print(f"\n[DÜŞÜK GÜVEN - {k}] en yakın istasyonu 15 km'den uzak ilçeler:")
        print(uzak[["ilce", f"{k}_istasyon", f"{k}_uzaklik_km"]].to_string(index=False))