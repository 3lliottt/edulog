"""
app.py
======
MektepControl Server — asosiy kirish nuqtasi.

Ishga tushirish:
  python app.py          → Development mode
  python app.py seed     → DB ga boshlang'ich ma'lumot yuklash

Endpointlar:
  /                   → Login sahifasiga yo'naltiradi
  /login              → Admin login
  /admin/*            → Admin panel (brauzer)
  /api/auth/*         → JWT autentifikatsiya (mobil)
  /api/attendance/*   → Davomat API (mobil)
  /api/app/*          → Konfiguratsiya API (mobil + admin)
"""

import os
import sys
from flask import Flask, redirect, url_for
from flask_jwt_extended import JWTManager
from flask_login import LoginManager
from flask_cors import CORS

from db import db, init_db


def create_app() -> Flask:
    app = Flask(__name__, template_folder="admin/templates")

    basedir = os.path.abspath(os.path.dirname(__file__)).replace('\\', '/')
    data_dir = f"{basedir}/data"
    os.makedirs(data_dir, exist_ok=True)

    app.config.update(
        SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-in-production"),
        JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "jwt-dev-secret-change-me"),
        JWT_ACCESS_TOKEN_EXPIRES  = __import__("datetime").timedelta(days=7),
        JWT_REFRESH_TOKEN_EXPIRES = __import__("datetime").timedelta(days=30),

        # 4 ta alohida SQLite database
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{data_dir}/auth.db",
        SQLALCHEMY_BINDS = {
            "school":     f"sqlite:///{data_dir}/school.db",
            "attendance": f"sqlite:///{data_dir}/attendance.db",
            "config":     f"sqlite:///{data_dir}/config.db",
        },
        SQLALCHEMY_TRACK_MODIFICATIONS = False,
    )

    # ── Extensionlar ──────────────────────────────────────────────────
    init_db(app)
    JWTManager(app)
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # Flask-Login
    login_manager = LoginManager(app)
    login_manager.login_view = "auth_web.login"
    login_manager.login_message = "Iltimos, tizimga kiring."

    @login_manager.user_loader
    def load_user(user_id):
        from db.auth_models import User
        return User.query.get(int(user_id))

    # ── Blueprintlar ──────────────────────────────────────────────────

    # Brauzer uchun
    from auth.routes import auth_web
    app.register_blueprint(auth_web)

    from admin.routes import admin_bp
    app.register_blueprint(admin_bp, url_prefix="/admin")

    # Mobil ilova uchun (API)
    from api.auth import auth_api
    app.register_blueprint(auth_api, url_prefix="/api/auth")

    from api.attendance import att_api
    app.register_blueprint(att_api, url_prefix="/api/attendance")

    from api.app_api import app_api
    app.register_blueprint(app_api, url_prefix="/api/app")

    from api.education import edu_api
    app.register_blueprint(edu_api, url_prefix="/api/education")

    @app.route("/")
    def index():
        return redirect(url_for("admin.dashboard"))

    @app.route("/mobile")
    def mobile_root():
        """Redirect to index.html so relative paths (css/, js/) work correctly."""
        return redirect("/mobile/index.html")

    @app.route("/mobile/<path:filename>")
    def mobile_app(filename="index.html"):
        """
        Mobil ilovani brauzerda test qilish uchun.
        http://localhost:5050/mobile → index.html
        APK build uchun bu kerak emas.
        """
        mobile_dir = os.path.join(os.path.dirname(__file__), "..", "mobile", "www")
        mobile_dir = os.path.abspath(mobile_dir)
        from flask import send_from_directory
        return send_from_directory(mobile_dir, filename)

    # ── Boshlang'ich sozlamalar ───────────────────────────────────────
    with app.app_context():
        from modules.config import ensure_defaults
        ensure_defaults()

    # ── Scheduler (har 10 daqiqada tekshiruv) ────────────────────────
    _start_scheduler(app)

    return app


def _start_scheduler(app: Flask):
    """
    Fon vazifalar — har 10 daqiqada ishga tushadi.
    Interval AppConfig da 'heartbeat_interval' kaliti orqali o'zgartiriladi.
    """
    try:
        from apscheduler.schedulers.background import BackgroundScheduler

        scheduler = BackgroundScheduler(timezone="Asia/Tashkent")
        scheduler.add_job(
            func=_check_inactive_teachers,
            args=[app],
            trigger="interval",
            minutes=10,
            id="inactive_check",
            replace_existing=True,
        )
        scheduler.start()
    except ImportError:
        print("[!] apscheduler yo'q — pip install apscheduler")


def _check_inactive_teachers(app: Flask):
    """
    Har 10 daqiqada: heartbeat bermagan o'qituvchilarni aniqlaydi.
    Zarur bo'lsa yangi bildirishnoma yaratadi.
    """
    import datetime
    with app.app_context():
        from db.attendance_models import TeacherAttendance, Notification
        from db import db as _db
        from db.config_models import AppConfig

        timeout = int(AppConfig.get("zone_exit_timeout", 12))
        threshold = datetime.datetime.utcnow() - datetime.timedelta(minutes=timeout)
        today = datetime.date.today()

        active_records = TeacherAttendance.query.filter(
            TeacherAttendance.date == today,
            TeacherAttendance.check_out_time.is_(None),
            TeacherAttendance.check_in_time.isnot(None),
        ).all()

        for rec in active_records:
            if rec.last_heartbeat and rec.last_heartbeat < threshold:
                # Allaqachon inactive bildirishnoma bormidi?
                recent = Notification.query.filter_by(
                    teacher_id=rec.teacher_id,
                    notification_type="inactive",
                    is_read=False,
                ).first()
                if recent is None:
                    now_local = datetime.datetime.utcnow() + datetime.timedelta(hours=5)
                    notif = Notification(
                        target_role="admin",
                        notification_type="inactive",
                        teacher_id=rec.teacher_id,
                        title="Ustoz aloqasi uzildi",
                        message=(
                            f"O'qituvchi #{rec.teacher_id} dan "
                            f"{timeout} daqiqadan beri signal kelmadi "
                            f"({now_local.strftime('%H:%M')})"
                        ),
                    )
                    _db.session.add(notif)

        _db.session.commit()


# ── Ishga tushirish ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "seed":
        app = create_app()
        with app.app_context():
            import seed
            seed.run()
        print("[+] Seed yakunlandi.")
    else:
        app = create_app()
        print("[*] MektepControl server ishga tushdi: http://localhost:5050")
        app.run(host="0.0.0.0", port=5050, debug=True)
