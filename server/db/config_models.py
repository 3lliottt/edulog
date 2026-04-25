"""
db/config_models.py
===================
DB: config.db
Dinamik sozlamalar va mobil ilova layouti.

Tablitsalar:
  app_config   → Kalit-qiymat sozlamalar (geo_radius, vibration_count, ...)
  app_layout   → Mobil ilova bo'limlari (JSON)
  translations → Ko'p tilli tarjimalar

Yangi sozlama qo'shish uchun faqat shu faylga yoki
AdminSettings sahifasiga yangi kalit kiritish yetarli.
"""

import json
import datetime
from db import db


# ── Standart sozlamalar ──────────────────────────────────────────────────────
# Yangi parametr qo'shmoqchi bo'lsangiz — shu lug'atga qo'shing.
DEFAULT_CONFIG = {
    "geo_radius":           ("200",    "GPS orqali ruxsat beriladigan radius (metr)"),
    "wifi_radius":          ("600",    "Wi-Fi orqali ruxsat beriladigan radius (metr)"),
    "heartbeat_interval":   ("10",     "Joylashuvni tekshirish intervali (daqiqa)"),
    "zone_exit_timeout":    ("12",     "Zonadan chiqish hisoblanadigan timeout (daqiqa)"),
    "vibration_count":      ("3",      "Bildirishnomada vibration soni"),
    "late_grace_minutes":   ("15",     "Kechikish imtiyozi (daqiqa)"),
    "check_in_open_hour":   ("07:00",  "Kelish qaydini ochish vaqti"),
    "notification_method":  ("polling","Bildirishnoma usuli: polling | fcm"),
    "fcm_server_key":       ("",       "Firebase Cloud Messaging server key (FCM uchun)"),
    "app_primary_color":    ("#1D4ED8","Ilova asosiy rangi (hex)"),
    "app_secondary_color":  ("#3B82F6","Ilova ikkilamchi rangi (hex)"),
    "app_font":             ("Inter",  "Ilova shrifti (Google Fonts nomi)"),
}


class AppConfig(db.Model):
    """
    Kalit-qiymat dinamik sozlamalar jadvali.

    Foydalanish:
      AppConfig.get("geo_radius", 200)    → int/str qaytaradi
      AppConfig.set("geo_radius", "300")  → Yangilaydi yoki yaratadi
    """

    __bind_key__ = "config"
    __tablename__ = "app_config"

    key         = db.Column(db.String(60), primary_key=True)
    value       = db.Column(db.Text, nullable=False, default="")
    description = db.Column(db.String(300), default="")
    updated_at  = db.Column(db.DateTime, default=datetime.datetime.utcnow,
                            onupdate=datetime.datetime.utcnow)

    # ── Statik metodlar (modul ichida ishlash uchun) ─────────────────
    @staticmethod
    def get(key: str, default=None):
        """Sozlamani qaytaradi. Topilmasa default qaytaradi."""
        rec = AppConfig.query.get(key)
        return rec.value if rec else (str(default) if default is not None else None)

    @staticmethod
    def set(key: str, value: str, description: str = ""):
        """Sozlamani yangilaydi yoki yangi yaratadi."""
        rec = AppConfig.query.get(key)
        if rec:
            rec.value = str(value)
            rec.updated_at = datetime.datetime.utcnow()
        else:
            from db import db as _db
            rec = AppConfig(key=key, value=str(value), description=description)
            _db.session.add(rec)

    @staticmethod
    def get_all() -> dict:
        """Barcha sozlamalarni {key: value} dict shaklida qaytaradi."""
        return {r.key: r.value for r in AppConfig.query.all()}

    def to_dict(self) -> dict:
        return {
            "key":         self.key,
            "value":       self.value,
            "description": self.description,
        }

    def __repr__(self):
        return f"<AppConfig {self.key}={self.value!r}>"


class AppLayout(db.Model):
    """
    Mobil ilova layouti — bo'limlar va ularning elementlari.

    Bitta yozuv (id=1). Qo'shimcha versiya raqami cache uchun ishlatiladi.

    sections_json namunasi:
    [
      {
        "id": "home",
        "label": "Bosh sahifa",
        "icon": "home",
        "order": 0,
        "widgets": ["checkin_card", "status_card", "today_info"]
      },
      {
        "id": "history",
        "label": "Tarix",
        "icon": "history",
        "order": 1,
        "widgets": ["attendance_list"]
      }
    ]

    Yangi bo'lim qo'shish uchun faqat sections_json ga yangi obyekt qo'shish kerak.
    Mobil ilova keyingi ochilishida uni ko'rsatadi.
    """

    __bind_key__ = "config"
    __tablename__ = "app_layout"

    id            = db.Column(db.Integer, primary_key=True)
    version       = db.Column(db.Integer, default=1)
    _sections     = db.Column("sections_json", db.Text, default="[]")
    updated_at    = db.Column(db.DateTime, default=datetime.datetime.utcnow,
                              onupdate=datetime.datetime.utcnow)

    @property
    def sections(self) -> list:
        try:
            return json.loads(self._sections or "[]")
        except Exception:
            return []

    @sections.setter
    def sections(self, value: list):
        self._sections = json.dumps(value, ensure_ascii=False)
        self.version += 1
        self.updated_at = datetime.datetime.utcnow()

    def to_dict(self) -> dict:
        return {
            "version":  self.version,
            "sections": self.sections,
        }

    def __repr__(self):
        return f"<AppLayout v{self.version} sections={len(self.sections)}>"


class Translation(db.Model):
    """
    Ko'p tilli tarjimalar.

    Foydalanish:
      translations['uz']['check_in_btn'] = "Kelishni belgilash"
      translations['ru']['check_in_btn'] = "Отметить приход"
    """

    __bind_key__ = "config"
    __tablename__ = "translations"

    id        = db.Column(db.Integer, primary_key=True)
    lang_code = db.Column(db.String(10), nullable=False, index=True)   # 'uz', 'ru', 'en'
    key       = db.Column(db.String(120), nullable=False)
    text      = db.Column(db.Text, default="")

    __table_args__ = (
        db.UniqueConstraint("lang_code", "key", name="uq_lang_key"),
    )

    def to_dict(self) -> dict:
        return {
            "lang_code": self.lang_code,
            "key":       self.key,
            "text":      self.text,
        }

    def __repr__(self):
        return f"<Translation {self.lang_code}.{self.key}>"
