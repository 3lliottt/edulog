"""
db/school_models.py
===================
DB: school.db
Maktab ma'lumotlari.

Tablitsalar:
  school_info  → Maktab nomi, koordinatalar, Wi-Fi SSID lar, radiuslar
"""

import json
import datetime
from db import db


class SchoolInfo(db.Model):
    """
    Maktabning asosiy ma'lumotlari.
    Bitta yozuv bo'ladi (id=1).

    Muhim maydonlar:
      latitude, longitude  → Maktab markazining GPS koordinatasi
      geo_radius           → GPS orqali ruxsat beriladigan radius (metr), standart 200m
      wifi_radius          → Wi-Fi orqali ruxsat beriladigan radius (metr), standart 600m
      wifi_ssids           → Maktab Wi-Fi tarmoqlari ro'yxati (JSON array)
    """

    __bind_key__ = "school"
    __tablename__ = "school_info"

    id          = db.Column(db.Integer, primary_key=True)
    name        = db.Column(db.String(200), default="Maktab")
    address     = db.Column(db.String(300), default="")
    latitude    = db.Column(db.Float, nullable=False, default=41.2995)
    longitude   = db.Column(db.Float, nullable=False, default=69.2401)
    geo_radius  = db.Column(db.Integer, default=200)   # metr
    wifi_radius = db.Column(db.Integer, default=600)   # metr

    # Wi-Fi SSID lar ro'yxati JSON formatida saqlanadi
    _wifi_ssids = db.Column("wifi_ssids", db.Text, default="[]")

    updated_at  = db.Column(db.DateTime, default=datetime.datetime.utcnow,
                            onupdate=datetime.datetime.utcnow)

    # ── wifi_ssids property (list ↔ JSON) ───────────────────────────
    @property
    def wifi_ssids(self) -> list:
        try:
            return json.loads(self._wifi_ssids or "[]")
        except Exception:
            return []

    @wifi_ssids.setter
    def wifi_ssids(self, value: list):
        self._wifi_ssids = json.dumps(value, ensure_ascii=False)

    def to_dict(self):
        return {
            "id":          self.id,
            "name":        self.name,
            "address":     self.address,
            "latitude":    self.latitude,
            "longitude":   self.longitude,
            "geo_radius":  self.geo_radius,
            "wifi_radius": self.wifi_radius,
            "wifi_ssids":  self.wifi_ssids,
        }

    def __repr__(self):
        return f"<SchoolInfo {self.name}>"
