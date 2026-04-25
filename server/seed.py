"""
seed.py
=======
Boshlang'ich ma'lumotlar — birinchi ishga tushirganda chaqiriladi.

Ishlatish:
  python app.py seed

Nima yaratadi:
  - 1 ta super_admin (admin / admin123)
  - 1 ta default o'qituvchi
  - Maktab ma'lumotlari (Toshkent koordinatalari)
  - Standard konfiguratsiya
"""

import sys, io
# Windows terminali uchun UTF-8 majburlash
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from db import db
from db.auth_models import User
from db.school_models import SchoolInfo
from db.config_models import AppConfig, AppLayout


def run():
    print("[*] Seed boshlandi...")

    # ── Super Admin ───────────────────────────────────────────────────
    if not User.query.filter_by(username="admin").first():
        admin = User(
            username="admin",
            full_name="Maktab Direktori",
            role="super_admin",
            is_active=True,
        )
        admin.set_password("admin123")
        db.session.add(admin)
        print("  [+] super_admin: admin / admin123")

    # ── Demo O'qituvchi ───────────────────────────────────────────────
    if not User.query.filter_by(username="teacher1").first():
        teacher = User(
            username="teacher1",
            full_name="Alisher Toshmatov",
            role="teacher",
            work_start="08:00",
            work_end="17:00",
            grace_minutes=15,
            is_active=True,
        )
        teacher.set_password("teacher123")
        db.session.add(teacher)
        print("  [+] teacher: teacher1 / teacher123")

    # ── Maktab ────────────────────────────────────────────────────────
    if not SchoolInfo.query.first():
        school = SchoolInfo(
            name="1-sonli Umumta'lim Maktabi",
            address="Toshkent shahri",
            latitude=41.2995,
            longitude=69.2401,
            geo_radius=200,
            wifi_radius=600,
        )
        school.wifi_ssids = ["Maktab_WiFi", "School_Net"]
        db.session.add(school)
        print("  [+] Maktab qo'shildi")

    db.session.commit()
    print("[+] Seed muvaffaqiyatli yakunlandi!")
    print()
    print("  Server:     http://localhost:5050")
    print("  Admin:      admin / admin123")
    print("  O'qituvchi: teacher1 / teacher123")
