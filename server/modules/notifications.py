"""
modules/notifications.py
========================
Bildirishnoma moduli.

Bu modul admin uchun bildirishnomalar bilan ishlaydi.
Hozircha: polling usuli (mobil ilova serverdan so'raydi).
Keyinchalik: FCM push notification qo'shish uchun shu faylga kelinadi.

Eksport funksiyalari:
  get_pending(limit)           → O'qilmagan bildirishnomalar
  mark_read(notification_id)   → O'qildi deb belgilash
  mark_all_read()              → Barchasini o'qildi deb belgilash
  get_count()                  → O'qilmagan soni
  vibrate_payload()            → Mobil ilovaga vibration buyrug'i
"""

import datetime
from db import db
from db.attendance_models import Notification


# ── Bildirishnomalarni olish ─────────────────────────────────────────────────

def get_pending(limit: int = 50) -> list:
    """
    So'nggi o'qilmagan bildirishnomalarni qaytaradi.
    Mobil admin ilovasi yoki web admin polling qiladi.
    """
    records = (
        Notification.query
        .filter_by(is_read=False)
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .all()
    )
    return [r.to_dict() for r in records]


def get_all(limit: int = 100) -> list:
    """So'nggi N ta bildirishnomani (o'qilgan ham) qaytaradi."""
    records = (
        Notification.query
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .all()
    )
    return [r.to_dict() for r in records]


def get_count() -> int:
    """O'qilmagan bildirishnomalar soni."""
    return Notification.query.filter_by(is_read=False).count()


# ── O'qildi belgilash ────────────────────────────────────────────────────────

def mark_read(notification_id: int) -> bool:
    """Bitta bildirishnomani o'qildi deb belgilaydi."""
    notif = Notification.query.get(notification_id)
    if notif is None:
        return False
    notif.is_read = True
    db.session.commit()
    return True


def mark_all_read():
    """Barcha o'qilmagan bildirishnomalarni o'qildi deb belgilaydi."""
    Notification.query.filter_by(is_read=False).update({"is_read": True})
    db.session.commit()


# ── Mobil payload ────────────────────────────────────────────────────────────

def vibrate_payload() -> dict:
    """
    Mobil ilova vibration buyrug'i uchun payload.
    Vibration soni AppConfig dan o'qiladi.

    Mobil ilova bu payloadni bildirishnoma bilan birga oladi va
    DEVICE.vibrate(count) ni chaqiradi.
    """
    from modules.config import get
    count = int(get("vibration_count", 3))
    return {"vibrate": True, "vibration_count": count}


# ── FCM (keyingi versiya uchun placeholder) ──────────────────────────────────

def send_fcm(token: str, title: str, body: str):
    """
    Firebase Cloud Messaging orqali push notification yuborish.
    
    Hozircha: polling ishlatiladi.
    FCM ni yoqish uchun:
      1. AppConfig da 'notification_method' = 'fcm' qiling
      2. AppConfig da 'fcm_server_key' ni kiriting
      3. Bu funksiyani to'ldiring (requests.post to FCM API)
    """
    # TODO: FCM implementation
    # import requests
    # key = AppConfig.get("fcm_server_key", "")
    # if not key: return
    # requests.post("https://fcm.googleapis.com/fcm/send", ...)
    pass
