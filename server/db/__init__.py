"""
db/__init__.py
==============
MektepControl — 4 ta alohida SQLite database.

  auth.db       → Foydalanuvchilar, parollar
  school.db     → Maktab ma'lumotlari
  attendance.db → Kelish/ketish, zona hodisalari, bildirishnomalar
  config.db     → Dinamik sozlamalar, layout, tarjimalar

Foydalanish:
  from db import db
  from db.auth_models import User

Yangi model qo'shish uchun:
  1. Tegishli *_models.py ga yangi class yozing
  2. __bind_key__ ni to'g'ri belgilang
  3. python app.py -- server ishga tushganda jadval avtomatik yaratiladi
"""

from flask_sqlalchemy import SQLAlchemy

# Yagona SQLAlchemy instance — barcha 4 DB ni boshqaradi
db = SQLAlchemy()


def init_db(app):
    """Flask ilovaga DB ni bog'laydi va barcha jadvallarni yaratadi."""
    db.init_app(app)

    # Barcha modellarni import qilib, create_all() ularni topsin
    with app.app_context():
        from . import auth_models        # noqa
        from . import school_models      # noqa
        from . import student_models     # noqa
        from . import schedule_models    # noqa
        from . import attendance_models  # noqa
        from . import config_models      # noqa
        db.create_all()

