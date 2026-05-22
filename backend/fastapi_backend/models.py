from pydantic import BaseModel
from typing import Optional

class IlceVerisi(BaseModel):
    """
    Bir ilçeye ait yeşil alan ve mevcut hava kalitesi verilerini temsil eden model.
    API yanıtlarında (GET /ilceler/{ilce_adi}) kullanılır.
    """
    ilce: str                  # İlçe adı
    yesil_alan_m2: float       # İlçedeki toplam yeşil alan (m²)
    nufus: int                 # İlçenin nüfusu
    kisi_basi_m2: float        # Kişi başına düşen yeşil alan (m²)
    pm25_degeri: Optional[float] = None  # YENİ: Veritabanındaki mevcut PM2.5 değeri

class TahminIstegi(BaseModel):
    """
    Kullanıcının harita üzerinden (slider ile) gönderdiği 
    yeni senaryo değerlerini temsil eden model.
    API isteklerinde (POST /api/tahmin-et) kullanılır.
    """
    nufus: int
    kisi_basi_m2: float
