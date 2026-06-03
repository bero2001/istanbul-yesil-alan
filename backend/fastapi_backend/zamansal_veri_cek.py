"""
zamansal_veri_cek.py
--------------------
İBB Açık Veri (GetAQIByStationId) servisinden istasyon bazlı SAATLİK geçmiş
hava kalitesi verisini çeker, temizler ve yıllık + kış ortalamalarına indirger.
Çıktı: Configs/istasyon_zamansal.json  ve  Configs/istasyon_zamansal.csv

ÖNEMLİ: Bu API PM2.5 SERVIS ETMIYOR. Concentration içinde gelenler:
PM10, SO2, O3, NO2, CO. Bu yüzden hedef kirleticiler PM10 ve NO2'dir.
(İstersen SO2/O3'ü HEDEF_KIRLETICILER'e ekleyebilirsin.)

KULLANIM:
    python zamansal_veri_cek.py
    python zamansal_veri_cek.py --debug   # tek ham kayıt yazdırır, alan adlarını teyit için

NOT: Kendi bilgisayarında çalıştır (api.ibb.gov.tr erişimi gerekir).
Bağımlılık: pip install requests python-dateutil
"""

import json
import time
import csv
import argparse
from datetime import datetime
from dateutil.relativedelta import relativedelta
import requests

# ---------------------------------------------------------------------------
# AYARLAR
# ---------------------------------------------------------------------------
ISTASYON_DOSYASI = "Configs/GetAQIStations.json"
CIKTI_JSON       = "Configs/istasyon_zamansal.json"
CIKTI_CSV        = "Configs/istasyon_zamansal.csv"

BASLANGIC = datetime(2020, 1, 1)     # tez kapsamı: 2020-2024 dönemi başı
BITIS     = datetime(2025, 1, 1)     # dönem sonu (hariç). "yillik_ort" = bu dönemin ortalaması.
# NOT: 5 yıl = istasyon başına ~60 aylık parça. API yavaş/flaky ise önce
# kısa bir aralıkla (tek ay) test et; veri dönmüyorsa pencereyi daralt.

BASE_URL  = "https://api.ibb.gov.tr/havakalitesi/OpenDataPortalHandler/GetAQIByStationId"
TARIH_FMT = "%d.%m.%Y %H:%M:%S"      # İBB formatı: dd.MM.yyyy HH:mm:ss

# Bu API'de gerçekten gelen alanlar: PM10, SO2, O3, NO2, CO.  PM2.5 YOK.
# Hedef kirleticiler (istersen "so2", "o3" ekle):
HEDEF_KIRLETICILER = ["pm10", "no2"]

# Concentration sözlüğündeki alan adları (case-insensitive aranır)
ALAN_ESLESME = {
    "pm10": ["PM10"],
    "no2":  ["NO2"],
    "so2":  ["SO2"],
    "o3":   ["O3"],
}

# Geçerli aralık (µg/m³). Dışındakiler sensör hatası sayılıp atılır. null/negatif/0 elenir.
GECERLI_ARALIK = {
    "pm10": (0.1, 1000),
    "no2":  (0.1, 1000),
    "so2":  (0.1, 1000),
    "o3":   (0.1, 1000),
}

KIS_AYLARI = {12, 1, 2}
MIN_TAMLIK = 0.70                    # %70 altı = düşük güven (işaretlenir)


def aylik_araliklar(bas, bit):
    parcalar, p = [], bas
    while p < bit:
        sonraki = min(p + relativedelta(months=1), bit)
        parcalar.append((p, sonraki))
        p = sonraki
    return parcalar


def alan_bul(concentration, anahtarlar):
    if not isinstance(concentration, dict):
        return None
    lower = {k.lower(): v for k, v in concentration.items()}
    for a in anahtarlar:
        if a.lower() in lower:
            return lower[a.lower()]
    return None


def gecerli_mi(deger, kirletici):
    if deger is None:
        return False
    try:
        d = float(deger)
    except (TypeError, ValueError):
        return False
    lo, hi = GECERLI_ARALIK[kirletici]
    return lo <= d <= hi


def istasyon_cek(station_id, debug=False):
    tum = []
    for bas, bit in aylik_araliklar(BASLANGIC, BITIS):
        params = {
            "StationId": station_id,
            "StartDate": bas.strftime(TARIH_FMT),
            "EndDate":   bit.strftime(TARIH_FMT),
        }
        try:
            r = requests.get(BASE_URL, params=params, timeout=60)
            r.raise_for_status()
            veri = r.json()
            if isinstance(veri, list):
                tum.extend(veri)
                if debug and veri:
                    print("\n--- HAM KAYIT ÖRNEĞİ ---")
                    print(json.dumps(veri[0], ensure_ascii=False, indent=2))
                    return tum
        except Exception as e:
            print(f"   [uyari] {bas:%Y-%m} parçası alınamadı: {e}")
        time.sleep(0.3)
    return tum


def ozetle(kayitlar):
    havuz = {k: {"yil": [], "kis": []} for k in ALAN_ESLESME}
    beklenen_saat = int((BITIS - BASLANGIC).total_seconds() // 3600)

    for kayit in kayitlar:
        rt = kayit.get("ReadTime")
        try:
            ay = datetime.fromisoformat(rt[:19]).month if rt else None
        except (ValueError, TypeError):
            ay = None
        konsantrasyon = kayit.get("Concentration") or {}
        for kirletici, anahtarlar in ALAN_ESLESME.items():
            ham = alan_bul(konsantrasyon, anahtarlar)
            if gecerli_mi(ham, kirletici):
                d = float(ham)
                havuz[kirletici]["yil"].append(d)
                if ay in KIS_AYLARI:
                    havuz[kirletici]["kis"].append(d)

    sonuc = {}
    for kirletici, g in havuz.items():
        yil, kis = g["yil"], g["kis"]
        n = len(yil)
        sonuc[kirletici] = {
            "yillik_ort":   round(sum(yil) / n, 2) if n else None,
            "kis_ort":      round(sum(kis) / len(kis), 2) if kis else None,
            "gecerli_saat": n,
            "tamlik":       round(n / beklenen_saat, 3) if beklenen_saat else 0,
            "olculuyor":    n > 0,
        }
    return sonuc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    with open(ISTASYON_DOSYASI, encoding="utf-8") as f:
        istasyonlar = json.load(f)

    print(f"{len(istasyonlar)} istasyon | dönem: {BASLANGIC:%Y-%m-%d} → {BITIS:%Y-%m-%d}")
    print(f"Hedef kirleticiler: {', '.join(HEDEF_KIRLETICILER)}  (PM2.5 bu API'de yok)\n")

    cikti = []
    for i, ist in enumerate(istasyonlar, 1):
        print(f"[{i}/{len(istasyonlar)}] {ist['Name']} çekiliyor...")
        kayitlar = istasyon_cek(ist["Id"], debug=args.debug)
        if args.debug:
            return

        ozet = ozetle(kayitlar)
        for k in HEDEF_KIRLETICILER:
            o = ozet[k]
            if o["olculuyor"] and o["tamlik"] < MIN_TAMLIK:
                print(f"   [DÜŞÜK GÜVEN] {k}: tamlık %{o['tamlik']*100:.0f}")
            elif not o["olculuyor"]:
                print(f"   [YOK] {k} bu istasyonda ölçülmüyor")

        cikti.append({
            "id": ist["Id"], "ad": ist["Name"],
            "location": ist.get("Location"), "olcumler": ozet,
        })

    with open(CIKTI_JSON, "w", encoding="utf-8") as f:
        json.dump(cikti, f, ensure_ascii=False, indent=2)
    print(f"\n✅ {CIKTI_JSON}")

    with open(CIKTI_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        basliklar = ["id", "ad", "location"]
        for k in HEDEF_KIRLETICILER:
            basliklar += [f"{k}_yillik", f"{k}_kis", f"{k}_olculuyor", f"{k}_tamlik"]
        w.writerow(basliklar)
        for c in cikti:
            satir = [c["id"], c["ad"], c["location"]]
            for k in HEDEF_KIRLETICILER:
                o = c["olcumler"][k]
                satir += [o["yillik_ort"], o["kis_ort"], o["olculuyor"], o["tamlik"]]
            w.writerow(satir)
    print(f"✅ {CIKTI_CSV}")


if __name__ == "__main__":
    main()