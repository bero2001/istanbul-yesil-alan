from pydantic import BaseModel
from typing import Optional


class IlceVerisi(BaseModel):
    """
    Bir ilçeye ait yeşil alan + ölçülen hava kalitesi (PM10, NO2) verileri.
    GET /ilceler/{ilce_adi} yanıtında kullanılır.
    """
    ilce: str
    yesil_alan_m2: float
    nufus: int
    kisi_basi_m2: float

    # Ölçülen hava kalitesi (2020–2024 dönem ortalaması, İBB istasyonları)
    pm10_yillik: Optional[float] = None
    pm10_kis: Optional[float] = None
    pm10_istasyon: Optional[str] = None
    pm10_uzaklik_km: Optional[float] = None

    no2_yillik: Optional[float] = None
    no2_kis: Optional[float] = None
    no2_istasyon: Optional[str] = None
    no2_uzaklik_km: Optional[float] = None


class TahminIstegi(BaseModel):
    """
    Slider ile gönderilen senaryo değerleri. POST /api/tahmin-et isteğinde kullanılır.
    """
    nufus: int
    kisi_basi_m2: float