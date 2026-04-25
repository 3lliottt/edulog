"""
api/auth.py
===========
Autentifikatsiya API endpointlari.

POST /api/auth/login   → Token olish
POST /api/auth/refresh → Tokenni yangilash
GET  /api/auth/me      → Joriy foydalanuvchi ma'lumotlari
"""

from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token, create_refresh_token,
    jwt_required, get_jwt_identity
)
import datetime
from db import db
from db.auth_models import User

auth_api = Blueprint("auth_api", __name__)


# ── POST /api/auth/login ─────────────────────────────────────────────────────

@auth_api.route("/login", methods=["POST"])
def login():
    """
    Kirish.
    Body: { "username": "...", "password": "..." }
    Returns: { access_token, refresh_token, user: {...} }
    """
    data     = request.get_json(silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()

    if not username or not password:
        return jsonify({"success": False, "message": "Username va parol kiritilmadi"}), 400

    user = User.query.filter_by(username=username).first()

    if not user or not user.check_password(password):
        return jsonify({"success": False, "message": "Noto'g'ri username yoki parol"}), 401

    if not user.is_active:
        return jsonify({"success": False, "message": "Hisob bloklangan"}), 403

    # Login vaqtini yangilash
    user.last_login = datetime.datetime.utcnow()
    db.session.commit()

    access_token  = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)

    return jsonify({
        "success":       True,
        "access_token":  access_token,
        "refresh_token": refresh_token,
        "user":          user.to_dict(),
    })


# ── POST /api/auth/refresh ───────────────────────────────────────────────────

@auth_api.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    """Yangi access token olish (refresh token bilan)."""
    uid  = get_jwt_identity()
    user = User.query.get(uid)
    if not user or not user.is_active:
        return jsonify({"success": False, "message": "Foydalanuvchi topilmadi"}), 401

    return jsonify({
        "success":      True,
        "access_token": create_access_token(identity=uid),
    })


# ── GET /api/auth/me ─────────────────────────────────────────────────────────

@auth_api.route("/me", methods=["GET"])
@jwt_required()
def me():
    """Joriy foydalanuvchi ma'lumotlari."""
    uid  = get_jwt_identity()
    user = User.query.get(uid)
    if not user:
        return jsonify({"success": False}), 404
    return jsonify({"success": True, "user": user.to_dict()})
