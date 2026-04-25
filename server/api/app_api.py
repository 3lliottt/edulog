"""
api/app_api.py
==============
Mobil ilova uchun ochiq (public) API endpointlari.
Bu endpointlar autentifikatsiya talab qilmaydi — ilova eng birinchi
ishga tushganda shu yerdan konfiguratsiyasini yuklab oladi.

GET /api/app/config         → Dinamik sozlamalar (radius, interval, tema ...)
GET /api/app/layout         → Mobil bo'limlar va ularning widget lari
GET /api/app/translations   → Tarjimalar (?lang=uz)

Admin uchun yozish endpointlari (JWT kerak):
PUT /api/app/config              → Sozlamani yangilash
PUT /api/app/layout              → Layout ni yangilash
PUT /api/app/school              → Maktab ma'lumotlarini yangilash
GET /api/app/monitoring          → Barcha o'qituvchilar real-time holati
"""

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from db.auth_models import User
import modules.config as cfg_module

app_api = Blueprint("app_api", __name__)


# ── GET /api/app/config ───────────────────────────────────────────────────────

@app_api.route("/config", methods=["GET"])
def get_config():
    """
    Mobil ilova uchun dinamik sozlamalar.
    Autentifikatsiya talab etilmaydi — ilova login sahifasidan oldin ham yuklab oladi.
    """
    return jsonify(cfg_module.get_mobile_config())


# ── GET /api/app/layout ───────────────────────────────────────────────────────

@app_api.route("/layout", methods=["GET"])
def get_layout():
    """
    Mobil bo'limlar royhati.
    Mobil ilova bu ro'yxatga qarab o'zini chizadi.
    """
    return jsonify(cfg_module.get_layout())


# ── GET /api/app/translations ─────────────────────────────────────────────────

@app_api.route("/translations", methods=["GET"])
def get_translations():
    """
    Tarjimalar.
    ?lang=uz  (default: uz)
    """
    lang = request.args.get("lang", "uz")
    return jsonify(cfg_module.get_translations(lang))


# ── PUT /api/app/config (admin) ───────────────────────────────────────────────

@app_api.route("/config", methods=["PUT"])
@jwt_required()
def update_config():
    """
    Bir yoki bir nechta sozlamani yangilaydi.
    Body: { "geo_radius": "300", "vibration_count": "5", ... }
    """
    uid  = get_jwt_identity()
    user = User.query.get(uid)
    if not user or user.role not in ("admin", "super_admin"):
        return jsonify({"success": False, "message": "Admin huquqi kerak"}), 403

    data = request.get_json(silent=True) or {}
    if not data:
        return jsonify({"success": False, "message": "Ma'lumot kiritilmadi"}), 400

    for key, value in data.items():
        cfg_module.set(key, value)

    return jsonify({"success": True, "updated": list(data.keys())})


# ── PUT /api/app/layout (admin) ───────────────────────────────────────────────

@app_api.route("/layout", methods=["PUT"])
@jwt_required()
def update_layout():
    """
    Mobil bo'limlarni yangilaydi.
    Body: { "sections": [...] }
    """
    uid  = get_jwt_identity()
    user = User.query.get(uid)
    if not user or user.role not in ("admin", "super_admin"):
        return jsonify({"success": False, "message": "Admin huquqi kerak"}), 403

    data     = request.get_json(silent=True) or {}
    sections = data.get("sections")
    if sections is None or not isinstance(sections, list):
        return jsonify({"success": False, "message": "sections ro'yxati kerak"}), 400

    cfg_module.set_layout(sections)
    return jsonify({"success": True, "version": cfg_module.get_layout()["version"]})


# ── PUT /api/app/school (admin) ───────────────────────────────────────────────

@app_api.route("/school", methods=["PUT"])
@jwt_required()
def update_school():
    """
    Maktab ma'lumotlarini yangilaydi.
    Body: { name, address, latitude, longitude, geo_radius, wifi_radius, wifi_ssids }
    """
    uid  = get_jwt_identity()
    user = User.query.get(uid)
    if not user or user.role not in ("admin", "super_admin"):
        return jsonify({"success": False, "message": "Admin huquqi kerak"}), 403

    from db.school_models import SchoolInfo
    from db import db

    data   = request.get_json(silent=True) or {}
    school = SchoolInfo.query.first()
    if school is None:
        school = SchoolInfo()
        db.session.add(school)

    if "name"        in data: school.name        = data["name"]
    if "address"     in data: school.address      = data["address"]
    if "latitude"    in data: school.latitude     = float(data["latitude"])
    if "longitude"   in data: school.longitude    = float(data["longitude"])
    if "geo_radius"  in data: school.geo_radius   = int(data["geo_radius"])
    if "wifi_radius" in data: school.wifi_radius  = int(data["wifi_radius"])
    if "wifi_ssids"  in data: school.wifi_ssids   = data["wifi_ssids"]

    db.session.commit()
    return jsonify({"success": True, "school": school.to_dict()})


# ── GET /api/app/monitoring (admin) ───────────────────────────────────────────

@app_api.route("/monitoring", methods=["GET"])
@jwt_required()
def monitoring():
    """
    Barcha faol o'qituvchilarning real-time holati.
    Admin dashboard polling qiladi (har 30 sek).
    """
    uid  = get_jwt_identity()
    user = User.query.get(uid)
    if not user or user.role not in ("admin", "super_admin"):
        return jsonify({"success": False, "message": "Admin huquqi kerak"}), 403

    import datetime
    from db.attendance_models import TeacherAttendance

    today    = datetime.date.today()
    teachers = User.query.filter_by(role="teacher", is_active=True).all()
    att_map  = {
        a.teacher_id: a
        for a in TeacherAttendance.query.filter_by(date=today).all()
    }

    result = []
    for t in teachers:
        a = att_map.get(t.id)
        result.append({
            "id":           t.id,
            "full_name":    t.full_name,
            "work_start":   t.work_start,
            "work_end":     t.work_end,
            "status":       a.status_label if a else "not_checked_in",
            "check_in":     a.check_in_time.isoformat() if a and a.check_in_time else None,
            "check_out":    a.check_out_time.isoformat() if a and a.check_out_time else None,
            "method":       a.check_in_method if a else None,
            "late_reason":  a.late_reason if a else None,
            "last_heartbeat": a.last_heartbeat.isoformat() if a and a.last_heartbeat else None,
        })

    return jsonify({"success": True, "teachers": result, "date": str(today)})
