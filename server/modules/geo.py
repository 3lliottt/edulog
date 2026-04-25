"""
modules/geo.py
==============
Geolokatsiya moduli — barcha joylashuv tekshiruvi shu yerda.

Tashqi modullar bu fayldan faqat quyidagi funksiyalarni chaqiradi:
  check_zone(lat, lon, ssids)  → Ustoz maktab zonasidami?
  distance_to_school(lat, lon) → Maktabdan masofani metrda qaytaradi

Sozlamalar (geo_radius, wifi_radius, wifi_ssids) server DB sidan o'qiladi.
O'zgartirish uchun admin panelidan yoki AppConfig.set() orqali yangilang.
"""

import math
from typing import TypedDict, List


# ── Return type ─────────────────────────────────────────────────────────────

class ZoneResult(TypedDict):
    allowed:    bool
    method:     str       # 'geo' | 'wifi' | 'none'
    distance_m: float
    message:    str


# ── Haversine formula ────────────────────────────────────────────────────────

def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Ikki GPS nuqtasi orasidagi masofani metrda qaytaradi.
    Yer sferik deb hisoblanadi (R ≈ 6 371 000 m).
    """
    R = 6_371_000
    phi1, phi2   = math.radians(lat1), math.radians(lat2)
    d_phi        = math.radians(lat2 - lat1)
    d_lambda     = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ── Asosiy tekshiruv funksiyasi ──────────────────────────────────────────────

def check_zone(lat: float, lon: float, ssids: List[str]) -> ZoneResult:
    """
    Ustoz maktab zonasidami?

    Tekshiruv tartibi:
      1. GPS radius (geo_radius, standart 200m) — eng aniq
      2. Wi-Fi + kengaytirilgan radius (wifi_radius, standart 600m)
         → Sababi: ustozlar o'z uylarida Wi-Fi hotspot qilishi mumkin,
           shuning uchun faqat Wi-Fi yetarli emas — GPS/masofa ham kerak.

    Args:
      lat, lon  → O'qituvchi telefonining GPS koordinatasi
      ssids     → O'qituvchi telefonida ko'rinayotgan Wi-Fi tarmoqlari

    Returns:
      ZoneResult: allowed, method, distance_m, message
    """
    from db.school_models import SchoolInfo
    from db.config_models import AppConfig

    school = SchoolInfo.query.first()
    if school is None:
        return ZoneResult(allowed=False, method="none",
                          distance_m=0.0, message="Maktab ma'lumotlari sozlanmagan")

    dist = haversine(lat, lon, school.latitude, school.longitude)

    # ── 1-tekshiruv: GPS radius ──────────────────────────────────────
    geo_radius = int(AppConfig.get("geo_radius", school.geo_radius))
    if dist <= geo_radius:
        return ZoneResult(
            allowed=True,
            method="geo",
            distance_m=round(dist, 1),
            message=f"GPS orqali tasdiqlandi ({round(dist)} m)"
        )

    # ── 2-tekshiruv: Wi-Fi + kengaytirilgan radius ───────────────────
    wifi_radius = int(AppConfig.get("wifi_radius", school.wifi_radius))
    if dist <= wifi_radius and ssids:
        school_ssids   = {s.strip().lower() for s in school.wifi_ssids}
        teacher_ssids  = {s.strip().lower() for s in ssids}
        common = school_ssids & teacher_ssids
        if common:
            matched = next(iter(common))
            return ZoneResult(
                allowed=True,
                method="wifi",
                distance_m=round(dist, 1),
                message=f"Wi-Fi orqali tasdiqlandi ({matched})"
            )

    # ── Ruxsat berilmadi ─────────────────────────────────────────────
    return ZoneResult(
        allowed=False,
        method="none",
        distance_m=round(dist, 1),
        message=f"Siz maktab hududida emassiz ({round(dist)} m uzoqda)"
    )


def distance_to_school(lat: float, lon: float) -> float:
    """
    O'qituvchidan maktabgacha masofani metrda qaytaradi.
    Maktab ma'lumotlari topilmasa -1 qaytaradi.
    """
    from db.school_models import SchoolInfo
    school = SchoolInfo.query.first()
    if school is None:
        return -1.0
    return round(haversine(lat, lon, school.latitude, school.longitude), 1)
