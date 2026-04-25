"""
db/auth_models.py
=================
DB: auth.db
Foydalanuvchilar va ularning rollari.

Rollar:
  super_admin  → Barcha sozlamalar
  admin        → Monitoring, hisobotlar
  teacher      → Mobil ilova orqali check-in
"""

import datetime
import bcrypt
from flask_login import UserMixin
from db import db


class User(UserMixin, db.Model):
    """Tizim foydalanuvchisi. UserMixin → Flask-Login uchun get_id() va boshqalar."""

    # auth.db → SQLALCHEMY_DATABASE_URI (default bind, no bind_key needed)
    __tablename__ = "users"

    id         = db.Column(db.Integer, primary_key=True)
    username   = db.Column(db.String(80), unique=True, nullable=False, index=True)
    full_name  = db.Column(db.String(120), nullable=False)
    role       = db.Column(db.String(20), nullable=False)   # super_admin | admin | teacher
    is_active  = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    last_login = db.Column(db.DateTime)

    # Parol (bcrypt hash)
    _password_hash = db.Column("password_hash", db.String(256), nullable=False)

    # O'qituvchi uchun qo'shimcha maydonlar (nullable — admin/super_admin uchun bo'sh)
    work_start    = db.Column(db.String(5), default="08:00")   # "HH:MM"
    work_end      = db.Column(db.String(5), default="17:00")
    grace_minutes = db.Column(db.Integer, default=15)   # kechikish imtiyozi (daqiqa)

    # ── Parol metodlari ──────────────────────────────────────────────
    def set_password(self, plain: str):
        self._password_hash = bcrypt.hashpw(
            plain.encode(), bcrypt.gensalt(rounds=12)
        ).decode()

    def check_password(self, plain: str) -> bool:
        return bcrypt.checkpw(plain.encode(), self._password_hash.encode())

    # ── Representation ───────────────────────────────────────────────
    def to_dict(self):
        return {
            "id":           self.id,
            "username":     self.username,
            "full_name":    self.full_name,
            "role":         self.role,
            "is_active":    self.is_active,
            "work_start":   self.work_start,
            "work_end":     self.work_end,
            "grace_minutes": self.grace_minutes,
        }

    def __repr__(self):
        return f"<User {self.username} ({self.role})>"
