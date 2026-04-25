"""
modules/attendance.py
=====================
Davomat moduli — barcha kelish/ketish logikasi shu yerda.

Bu modul barcha davomat amallarini bajaradi va natijani qaytaradi.
API endpointlari faqat bu modulni chaqiradi — hech qanday logika
API faylida bo'lmasin.

Eksport funksiyalari:
  check_in(teacher_id, lat, lon, ssids)
  check_out(teacher_id)
  heartbeat(teacher_id, lat, lon, ssids)
  submit_late_reason(teacher_id, reason)
  submit_leave_request(teacher_id, date, reason)
"""

import datetime
from typing import List, Optional
from db import db
from db.attendance_models import (
    TeacherAttendance, ZoneEvent, LeaveRequest, Notification
)
from modules.geo import check_zone


# ── Ichki yordamchi funksiyalar ──────────────────────────────────────────────

def _local_now() -> datetime.datetime:
    """UTC+5 (Toshkent) da hozirgi vaqt."""
    return datetime.datetime.utcnow() + datetime.timedelta(hours=5)


def _get_or_create_today_record(teacher_id: int) -> TeacherAttendance:
    """Bugungi yozuvni qaytaradi, yo'q bo'lsa yangi yaratadi."""
    today = datetime.date.today()
    rec = TeacherAttendance.query.filter_by(teacher_id=teacher_id, date=today).first()
    if rec is None:
        rec = TeacherAttendance(teacher_id=teacher_id, date=today)
        db.session.add(rec)
    return rec


def _is_late(teacher_id: int, check_in_local: datetime.datetime) -> bool:
    """
    O'qituvchi kechikdimi?
    Ish boshlanish vaqti + grace_minutes bilan taqqoslanadi.
    Grace minutes (imtiyoz) ham AppConfig'dan olinadi.
    """
    from db.auth_models import User
    from db.config_models import AppConfig

    user = User.query.get(teacher_id)
    if user is None:
        return False

    work_start_str = user.work_start or "08:00"
    grace_minutes = int(AppConfig.get("late_grace_minutes", user.grace_minutes or 15))

    h, m = map(int, work_start_str.split(":"))
    deadline = check_in_local.replace(hour=h, minute=m, second=0, microsecond=0)
    deadline += datetime.timedelta(minutes=grace_minutes)

    return check_in_local > deadline


def _create_notification(ntype: str, teacher_id: int, title: str, message: str):
    """Admin uchun bildirishnoma yaratadi."""
    notif = Notification(
        target_role="admin",
        notification_type=ntype,
        teacher_id=teacher_id,
        title=title,
        message=message,
    )
    db.session.add(notif)


# ── Asosiy funksiyalar ───────────────────────────────────────────────────────

def check_in(teacher_id: int, lat: float, lon: float, ssids: List[str]) -> dict:
    """
    O'qituvchi kelishini qayd etadi.

    Muvaffaqiyatli bo'lsa:
      { success: True, method: 'geo'|'wifi', late: bool, reason_required: bool }

    Muvaffaqiyatsiz bo'lsa:
      { success: False, message: str, distance_m: float }
    """
    today = datetime.date.today()

    # Allaqachon check-in qilinganmi?
    existing = TeacherAttendance.query.filter_by(teacher_id=teacher_id, date=today).first()
    if existing and existing.check_in_time:
        return {"success": False, "message": "Bugun allaqachon kelish qayd etilgan"}

    # Zona tekshiruvi
    zone = check_zone(lat, lon, ssids)
    if not zone["allowed"]:
        return {
            "success":    False,
            "message":    zone["message"],
            "distance_m": zone["distance_m"],
        }

    # Yozuvni yangilash
    now_utc   = datetime.datetime.utcnow()
    now_local = _local_now()
    rec = _get_or_create_today_record(teacher_id)
    rec.check_in_time   = now_utc
    rec.check_in_method = zone["method"]
    rec.last_heartbeat  = now_utc

    # Kechikish tekshiruvi
    is_late = _is_late(teacher_id, now_local)
    if is_late:
        _create_notification(
            "late", teacher_id,
            "Ustoz kechikdi",
            f"O'qituvchi #{teacher_id} {now_local.strftime('%H:%M')} da keldi (kechikkan)"
        )

    db.session.commit()

    return {
        "success":         True,
        "method":          zone["method"],
        "distance_m":      zone["distance_m"],
        "late":            is_late,
        "reason_required": is_late,   # Kechikkan bo'lsa sabab kiritish kerak
    }


def check_out(teacher_id: int) -> dict:
    """
    O'qituvchi ketishini qayd etadi.
    Faqat check-in qilingan bo'lsa ishlaydi.

    Ish tugash vaqtidan oldin ketsa, early_checkout_minutes saqlanadi.
    Director monitoring da bu ko'rinadi.
    """
    from db.auth_models import User
    today = datetime.date.today()
    rec = TeacherAttendance.query.filter_by(
        teacher_id=teacher_id, date=today
    ).first()

    if not rec or not rec.check_in_time:
        return {"success": False, "message": "Avval kelish qayd etilmagan"}
    if rec.check_out_time:
        return {"success": False, "message": "Allaqachon ketish qayd etilgan"}

    now_utc   = datetime.datetime.utcnow()
    now_local = _local_now()
    rec.check_out_time   = now_utc
    rec.check_out_method = "manual"

    # Erta ketish hisoblash
    user = User.query.get(teacher_id)
    if user and user.work_end:
        h, m = map(int, user.work_end.split(":"))
        work_end_dt = now_local.replace(hour=h, minute=m, second=0, microsecond=0)
        early_seconds = (work_end_dt - now_local).total_seconds()
        if early_seconds > 60:  # 1 daqiqadan ko'p erta ketsa
            rec.early_checkout_minutes = int(early_seconds / 60)
            # Admin uchun bildirishnoma
            _create_notification(
                "early_checkout", teacher_id,
                "Ustoz erta ketdi",
                f"O'qituvchi #{teacher_id} ish vaqtidan {rec.early_checkout_minutes} daqiqa oldin ketdi "
                f"(ish tugashi: {user.work_end}, ketish: {now_local.strftime('%H:%M')})"
            )

    db.session.commit()
    return {
        "success":                True,
        "early_checkout_minutes": rec.early_checkout_minutes,
    }

def check_in_with_excuse(
    teacher_id: int, lat: Optional[float], lon: Optional[float],
    ssids: List[str], reason: str
) -> dict:
    """
    Ariza bilan kelishni qayd etadi — ustoz maktabda bo'lmagan bo'lsa.

    GPS tekshiruvi MAJBURIY EMAS, lekin agar koordinat berilsa — qayd etiladi.
    Sabab matni kamida 2 so'zdan iborat bo'lishi kerak (frontend ham tekshiradi).

    Muvaffaqiyatli bo'lsa:
      { success: True, method: 'excuse', excuse_reason: str }

    Admin bildirishnomasi yaratiladi.
    """
    reason = reason.strip()
    words  = [w for w in reason.split() if w]
    if len(words) < 2:
        return {"success": False, "message": "Sabab kamida 2 so'zdan iborat bo'lishi kerak"}

    today = datetime.date.today()
    existing = TeacherAttendance.query.filter_by(teacher_id=teacher_id, date=today).first()
    if existing and existing.check_in_time:
        return {"success": False, "message": "Bugun allaqachon kelish qayd etilgan"}

    now_utc   = datetime.datetime.utcnow()
    now_local = _local_now()
    rec = _get_or_create_today_record(teacher_id)
    rec.check_in_time   = now_utc
    rec.check_in_method = "excuse"  # Geolokatsiya bo'lmagan, ariza bilan keldi
    rec.last_heartbeat  = now_utc
    rec.excuse_reason   = reason

    # GPS bo'lsa ham qayd etamiz (log uchun)
    if lat is not None and lon is not None:
        from db.attendance_models import HeartbeatLog
        hlog = HeartbeatLog(
            teacher_id=teacher_id,
            latitude=lat, longitude=lon,
            in_zone=False, distance_m=0
        )
        db.session.add(hlog)

    # Kechikishmi?
    is_late = _is_late(teacher_id, now_local)

    # Admin bildirishnomasi
    _create_notification(
        "excuse_checkin", teacher_id,
        "Ustoz ariza bilan keldi",
        f"O'qituvchi #{teacher_id} {now_local.strftime('%H:%M')} da ariza bilan keldi. "
        f"Sabab: {reason[:100]}"
    )

    db.session.commit()
    return {
        "success":         True,
        "method":          "excuse",
        "late":            is_late,
        "excuse_reason":   reason,
        "reason_required": False,
    }


def heartbeat(teacher_id: int, lat: float, lon: float, ssids: List[str]) -> dict:
    """
    Har 10 daqiqada mobil ilovadan keladi.
    Ustoz hali zonada ekanligini tasdiqlaydi.

    Agar ustoz zonadan chiqqan bo'lsa:
      - ZoneEvent('exit') yaratiladi
      - Admin bildirishnomasi yaratiladi
      - { success: True, in_zone: False } qaytariladi

    Agar zones qaytib kirgan bo'lsa:
      - ZoneEvent('enter') yaratiladi
      - Admin xabardor qilinadi
    """
    today = datetime.date.today()
    rec = TeacherAttendance.query.filter_by(
        teacher_id=teacher_id, date=today, check_out_time=None
    ).first()

    if not rec or not rec.check_in_time:
        return {"success": False, "message": "Aktiv kelish yozuvi topilmadi"}

    from db.attendance_models import HeartbeatLog

    zone = check_zone(lat, lon, ssids)
    now_utc = datetime.datetime.utcnow()

    # Log yaratamiz
    hlog = HeartbeatLog(
        teacher_id=teacher_id,
        latitude=lat,
        longitude=lon,
        in_zone=zone["allowed"],
        distance_m=zone.get("distance_m", 0)
    )
    db.session.add(hlog)
    db.session.commit()

    if zone["allowed"]:
        # Zonada — last_heartbeat ni yangilaymiz
        rec.last_heartbeat = now_utc

        # Oldingi hodisa "exit" bo'lsa, qayta kirgani qayd etiladi
        last_event = ZoneEvent.query.filter_by(
            teacher_id=teacher_id
        ).order_by(ZoneEvent.timestamp.desc()).first()

        if last_event and last_event.event_type == "exit":
            ev = ZoneEvent(
                teacher_id=teacher_id,
                event_type="enter",
                latitude=lat, longitude=lon,
                distance_m=zone["distance_m"],
                notified_admin=True,
            )
            db.session.add(ev)
            now_local = _local_now()
            _create_notification(
                "zone_enter", teacher_id,
                "Ustoz zonaga qaytdi",
                f"O'qituvchi #{teacher_id} {now_local.strftime('%H:%M')} da maktab zonasiga qaytdi"
            )

        db.session.commit()
        return {"success": True, "in_zone": True}

    else:
        # Zonadan tashqarida — exit hodisasi yaratamiz
        last_event = ZoneEvent.query.filter_by(
            teacher_id=teacher_id
        ).order_by(ZoneEvent.timestamp.desc()).first()

        # Ikki ketma-ket exit ni qaydlamaymiz
        if not last_event or last_event.event_type != "exit":
            ev = ZoneEvent(
                teacher_id=teacher_id,
                event_type="exit",
                latitude=lat, longitude=lon,
                distance_m=zone["distance_m"],
                notified_admin=True,
            )
            db.session.add(ev)
            now_local = _local_now()
            _create_notification(
                "zone_exit", teacher_id,
                "Ustoz zonadan chiqdi",
                f"O'qituvchi #{teacher_id} {now_local.strftime('%H:%M')} da maktab zonasidan chiqdi ({round(zone['distance_m'])} m)"
            )
            db.session.commit()

        return {"success": True, "in_zone": False, "distance_m": zone["distance_m"]}


def submit_late_reason(teacher_id: int, reason: str) -> dict:
    """Kechikish sababini yozadi."""
    today = datetime.date.today()
    rec = TeacherAttendance.query.filter_by(teacher_id=teacher_id, date=today).first()
    if not rec:
        return {"success": False, "message": "Bugungi yozuv topilmadi"}
    rec.late_reason = reason.strip()
    db.session.commit()
    return {"success": True}


def submit_leave_request(teacher_id: int, date: datetime.date, reason: str) -> dict:
    """Ustoz ariza yuboradi (kelmay qolish sababi)."""
    # Bir kun uchun bitta ariza
    existing = LeaveRequest.query.filter_by(
        teacher_id=teacher_id, date=date
    ).first()
    if existing:
        return {"success": False, "message": "Bu kun uchun ariza allaqachon yuborilgan"}

    req = LeaveRequest(
        teacher_id=teacher_id,
        date=date,
        reason=reason.strip(),
    )
    db.session.add(req)

    _create_notification(
        "leave", teacher_id,
        "Yangi ariza",
        f"O'qituvchi #{teacher_id} {date} kuni uchun ariza yubordi: {reason[:80]}"
    )
    db.session.commit()
    return {"success": True}


def get_today_record(teacher_id: int) -> Optional[dict]:
    """Bugungi davomat yozuvini dict shaklida qaytaradi."""
    today = datetime.date.today()
    rec = TeacherAttendance.query.filter_by(teacher_id=teacher_id, date=today).first()
    return rec.to_dict() if rec else None


def get_history(teacher_id: int, limit: int = 30) -> List[dict]:
    """O'qituvchining so'nggi N kunlik tarixini qaytaradi."""
    records = TeacherAttendance.query.filter_by(teacher_id=teacher_id) \
        .order_by(TeacherAttendance.date.desc()).limit(limit).all()
    return [r.to_dict() for r in records]
