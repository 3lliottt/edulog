"""
api/attendance.py
=================
Davomat API endpointlari — mobil ilova uchun.

POST /api/attendance/check-in        → Kelishni qayd etish
POST /api/attendance/check-out       → Ketishni qayd etish
POST /api/attendance/heartbeat       → Joylashuvni tasdiqlash (har 10 daqiqa)
POST /api/attendance/late-reason     → Kechikish sababi
POST /api/attendance/leave-request   → Ariza yuborish
GET  /api/attendance/today           → Bugungi holat
GET  /api/attendance/history         → Tarix
GET  /api/attendance/zone-log        → Zona kirish/chiqish tarixi (admin uchun)
GET  /api/attendance/notifications   → O'qilmagan bildirishnomalar (admin polling)
POST /api/attendance/notifications/read/<id>  → O'qildi belgilash
"""

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
import datetime

from db import db
from db.auth_models import User
from db.attendance_models import ZoneEvent, Notification
import modules.attendance as att_module
import modules.notifications as notif_module

att_api = Blueprint("att_api", __name__)


# ── Yordamchi ────────────────────────────────────────────────────────────────

def _teacher_or_error():
    """Joriy foydalanuvchini qaytaradi. Teacher bo'lmasa xato."""
    uid  = get_jwt_identity()
    user = User.query.get(uid)
    if not user:
        return None, jsonify({"success": False, "message": "Token noto'g'ri"}), 401
    if user.role != "teacher":
        return None, jsonify({"success": False, "message": "Faqat o'qituvchilar uchun"}), 403
    return user, None, None


def _admin_or_error():
    """Admin yoki super_admin bo'lmasa xato."""
    uid  = get_jwt_identity()
    user = User.query.get(uid)
    if not user:
        return None, jsonify({"success": False}), 401
    if user.role not in ("admin", "super_admin"):
        return None, jsonify({"success": False, "message": "Admin huquqi kerak"}), 403
    return user, None, None


# ── POST /api/attendance/check-in ────────────────────────────────────────────

@att_api.route("/check-in", methods=["POST"])
@jwt_required()
def check_in():
    """
    O'qituvchi kelishini qayd etadi.
    Body: { latitude, longitude, wifi_ssids: [] }
    """
    teacher, err, code = _teacher_or_error()
    if err:
        return err, code

    data  = request.get_json(silent=True) or {}
    lat   = data.get("latitude")
    lon   = data.get("longitude")
    ssids = data.get("wifi_ssids", [])

    if lat is None or lon is None:
        return jsonify({"success": False, "message": "GPS koordinatalari kerak"}), 400

    result = att_module.check_in(teacher.id, float(lat), float(lon), ssids)

    # Vibration payload qo'shamiz
    if result["success"]:
        result["vibrate"] = notif_module.vibrate_payload()

    return jsonify(result)


# ── POST /api/attendance/check-out ───────────────────────────────────────────

@att_api.route("/check-out", methods=["POST"])
@jwt_required()
def check_out():
    """O'qituvchi ketishini qayd etadi. Istalgan vaqtda bo'ladi, erta ketish minutlari hisoblanadi."""
    teacher, err, code = _teacher_or_error()
    if err:
        return err, code

    result = att_module.check_out(teacher.id)
    return jsonify(result)


# ── POST /api/attendance/check-in-with-excuse ────────────────────────────────

@att_api.route("/check-in-with-excuse", methods=["POST"])
@jwt_required()
def check_in_with_excuse():
    """
    Ariza bilan kelishni qayd etadi — ustoz maktab zonasida bo'lmagan payt.

    Body: { latitude, longitude, reason: "kamida ikki so'z" }

    Geolokatsiya MAJBURIY EMAS (yo'q bo'lsa null yuboriladi).
    Reason kamida 2 so'zdan iborat bo'lishi kerak.
    """
    teacher, err, code = _teacher_or_error()
    if err:
        return err, code

    data   = request.get_json(silent=True) or {}
    lat    = data.get("latitude")
    lon    = data.get("longitude")
    ssids  = data.get("wifi_ssids", [])
    reason = data.get("reason", "").strip()

    if not reason:
        return jsonify({"success": False, "message": "Sabab matni kiritilmadi"}), 400

    result = att_module.check_in_with_excuse(
        teacher.id,
        float(lat) if lat is not None else None,
        float(lon) if lon is not None else None,
        ssids,
        reason,
    )
    return jsonify(result)


# ── POST /api/attendance/heartbeat ───────────────────────────────────────────

@att_api.route("/heartbeat", methods=["POST"])
@jwt_required()
def heartbeat():
    """
    Har N daqiqada mobil ilovadan keladi.
    Body: { latitude, longitude, wifi_ssids: [] }

    Agar zonadan chiqilgan bo'lsa: { in_zone: false } qaytaradi.
    """
    teacher, err, code = _teacher_or_error()
    if err:
        return err, code

    data  = request.get_json(silent=True) or {}
    lat   = data.get("latitude")
    lon   = data.get("longitude")
    ssids = data.get("wifi_ssids", [])

    if lat is None or lon is None:
        return jsonify({"success": False, "message": "GPS koordinatalari kerak"}), 400

    result = att_module.heartbeat(teacher.id, float(lat), float(lon), ssids)
    return jsonify(result)


# ── POST /api/attendance/late-reason ─────────────────────────────────────────

@att_api.route("/late-reason", methods=["POST"])
@jwt_required()
def late_reason():
    """
    Kechikish sababini qayd etadi.
    Body: { "reason": "Yo'l tirbandligi" }
    """
    teacher, err, code = _teacher_or_error()
    if err:
        return err, code

    data   = request.get_json(silent=True) or {}
    reason = data.get("reason", "").strip()
    if not reason:
        return jsonify({"success": False, "message": "Sabab matni kiritilmadi"}), 400

    result = att_module.submit_late_reason(teacher.id, reason)
    return jsonify(result)


# ── POST /api/attendance/leave-request ───────────────────────────────────────

@att_api.route("/leave-request", methods=["POST"])
@jwt_required()
def leave_request():
    """
    Ariza yuborish — kelmay qolish sababi.
    Body: { "date": "2026-04-21", "reason": "..." }
    """
    teacher, err, code = _teacher_or_error()
    if err:
        return err, code

    data   = request.get_json(silent=True) or {}
    reason = data.get("reason", "").strip()
    date_s = data.get("date", str(datetime.date.today()))

    if not reason:
        return jsonify({"success": False, "message": "Sabab matni kiritilmadi"}), 400

    try:
        date = datetime.date.fromisoformat(date_s)
    except ValueError:
        return jsonify({"success": False, "message": "Sana formati noto'g'ri (YYYY-MM-DD)"}), 400

    result = att_module.submit_leave_request(teacher.id, date, reason)
    return jsonify(result)


# ── GET /api/attendance/today ─────────────────────────────────────────────────

@att_api.route("/today", methods=["GET"])
@jwt_required()
def today():
    """Bugungi davomat yozuvini qaytaradi."""
    uid    = get_jwt_identity()
    record = att_module.get_today_record(uid)
    return jsonify({"success": True, "record": record})


# ── GET /api/attendance/history ───────────────────────────────────────────────

@att_api.route("/history", methods=["GET"])
@jwt_required()
def history():
    """O'qituvchining davomat tarixini qaytaradi."""
    uid    = get_jwt_identity()
    limit  = request.args.get("limit", 30, type=int)
    records = att_module.get_history(uid, limit)
    return jsonify({"success": True, "records": records})


# ── GET /api/attendance/zone-log (admin) ─────────────────────────────────────

@att_api.route("/zone-log", methods=["GET"])
@jwt_required()
def zone_log():
    """
    Bugungi zona kirish/chiqish hodisalari.
    teacher_id query param bilan bitta ustoz filterlash mumkin.
    """
    _, err, code = _admin_or_error()
    if err:
        return err, code

    today = datetime.date.today()
    query = ZoneEvent.query.filter(
        db.func.date(ZoneEvent.timestamp) == today
    ).order_by(ZoneEvent.timestamp.desc())

    teacher_id = request.args.get("teacher_id", type=int)
    if teacher_id:
        query = query.filter_by(teacher_id=teacher_id)

    events = [e.to_dict() for e in query.limit(200).all()]
    return jsonify({"success": True, "events": events})


# ── GET /api/attendance/notifications (admin polling) ────────────────────────

@att_api.route("/notifications", methods=["GET"])
@jwt_required()
def notifications():
    """Admin uchun o'qilmagan bildirishnomalar (polling)."""
    _, err, code = _admin_or_error()
    if err:
        return err, code

    items = notif_module.get_pending()
    count = notif_module.get_count()
    return jsonify({
        "success": True,
        "count":   count,
        "items":   items,
        **(notif_module.vibrate_payload() if items else {"vibrate": False}),
    })


# ── POST /api/attendance/notifications/read/<id> ──────────────────────────────

@att_api.route("/notifications/read/<int:nid>", methods=["POST"])
@jwt_required()
def notification_read(nid: int):
    """Bitta bildirishnomani o'qildi deb belgilaydi."""
    _, err, code = _admin_or_error()
    if err:
        return err, code

    ok = notif_module.mark_read(nid)
    return jsonify({"success": ok})


# ── POST /api/attendance/notifications/read-all ───────────────────────────────

@att_api.route("/notifications/read-all", methods=["POST"])
@jwt_required()
def notifications_read_all():
    """Barcha bildirishnomalarni o'qildi deb belgilaydi."""
    _, err, code = _admin_or_error()
    if err:
        return err, code

    notif_module.mark_all_read()
    return jsonify({"success": True})
