import json
import requests
import time
import re

# BURAYA KENDİ OPENWEATHER API ANAHTARINI YAPIŞTIR
API_KEY = "1cb781465246ae9bc0a94ae589fe568a"

dosya_yolu = "Configs/GetAQIStations.json"
with open(dosya_yolu, "r", encoding="utf-8") as f:
    istasyonlar = json.load(f)

gecerli_istasyonlar = []

print("OpenWeatherMap'ten güncel AQI verileri çekiliyor...\n")

for istasyon in istasyonlar:
    istasyon_adi = istasyon["Name"]
    koordinat = istasyon["Location"] # Örnek: "POINT (29.024512 41.100072)"

    # Regex ile X (Boylam) ve Y (Enlem) koordinatlarını ayıklıyoruz
    match = re.search(r"POINT \(([\d\.]+) ([\d\.]+)\)", koordinat)
    if match:
        lon = match.group(1) # Boylam
        lat = match.group(2) # Enlem

        # OpenWeather Air Pollution API URL'si
        url = f"http://api.openweathermap.org/data/2.5/air_pollution?lat={lat}&lon={lon}&appid={API_KEY}"

        try:
            response = requests.get(url)
            veri = response.json()
            
            # Eğer API'den veri başarılı geldiyse
            if "list" in veri and len(veri["list"]) > 0:
                # OpenWeather AQI skalası 1 (Çok İyi) ile 5 (Çok Kötü) arasındadır.
                owm_aqi = veri["list"][0]["main"]["aqi"]
                
                # Biz bunu haritada renkli gösterebilmek için 0-150 skalasına uyarlayalım
                # 1 => 25 (Yeşil/İyi), 2 => 50 (Sarı/Orta), 3 => 80 (Turuncu), 4 => 110 (Kırmızı) vb.
                pm25_degeri = veri["list"][0]["components"]["pm2_5"]
                print(f"[BAŞARILI] {istasyon_adi}: PM2.5 Değeri = {pm25_degeri}")

                gecerli_istasyonlar.append({
                    "ad": istasyon_adi,
                    "aqi": pm25_degeri,
                    "lat": float(lat),
                    "lon": float(lon)
                })
            else:
                print(f"[HATA] {istasyon_adi} için veri boş. Gelen Cevap: {veri}")

        except Exception as e:
            print(f"[HATA] {istasyon_adi}: Bağlantı sorunu - {e}")

    # API'yi yormamak için kısa bir bekleme
    time.sleep(0.2)

print("\n--- İŞLEM TAMAMLANDI ---")
print(f"Toplam {len(istasyonlar)} istasyonun {len(gecerli_istasyonlar)} tanesinden harika veri alındı.")

kayit_yolu = "Configs/Guncel_AQI_Verileri.json"
with open(kayit_yolu, "w", encoding="utf-8") as f:
    json.dump(gecerli_istasyonlar, f, ensure_ascii=False, indent=4)

print(f"Bomba gibi güncel veriler '{kayit_yolu}' dosyasına kaydedildi!")