"""
modules/config.py
=================
Config moduli — dinamik sozlamalar va mobil ilova layouti.

Eksport funksiyalari:
  get(key, default)          → Bitta sozlamani qaytaradi
  set(key, value)            → Sozlamani yangilaydi
  get_all()                  → Barcha sozlamalarni dict qaytaradi
  get_mobile_config()        → Mobil ilova uchun kerakli sozlamalar (int/float)
  get_layout()               → Mobil ilova bo'limlari
  set_layout(sections)       → Bo'limlarni yangilaydi
  get_translations(lang)     → Tarjimalarni qaytaradi
  ensure_defaults()          → Standart sozlamalar mavjudligini ta'minlaydi
"""

from db import db
from db.config_models import AppConfig, AppLayout, Translation, DEFAULT_CONFIG


# ── Sozlamalar ───────────────────────────────────────────────────────────────

def get(key: str, default=None):
    """
    Bitta sozlamani qaytaradi.
    Qiymat int yoki float bo'lishi kerak bo'lsa, o'zingiz convert qiling:
      int(config.get('geo_radius', 200))
    """
    return AppConfig.get(key, default)


def set(key: str, value, description: str = ""):
    """Sozlamani yangilaydi va DBga saqlaydi."""
    AppConfig.set(key, str(value), description)
    db.session.commit()


def get_all() -> dict:
    """Barcha sozlamalarni {key: value} shaklida qaytaradi."""
    return AppConfig.get_all()


def get_mobile_config() -> dict:
    """
    Mobil ilova uchun kerakli sozlamalar — barcha qiymatlar to'g'ri tiplarda.
    Bu endpoint /api/app/config orqali mobil ilovaga uzatiladi.
    """
    from db.school_models import SchoolInfo
    school = SchoolInfo.query.first()

    return {
        # Geolokatsiya
        "geo_radius":         int(get("geo_radius", 200)),
        "wifi_radius":        int(get("wifi_radius", 600)),
        # Heartbeat
        "heartbeat_interval": int(get("heartbeat_interval", 10)),
        "zone_exit_timeout":  int(get("zone_exit_timeout", 12)),
        # Bildirishnoma
        "vibration_count":    int(get("vibration_count", 3)),
        "notification_method": get("notification_method", "polling"),
        # Kechikish
        "late_grace_minutes": int(get("late_grace_minutes", 15)),
        "check_in_open_hour": get("check_in_open_hour", "07:00"),
        # Dizayn (Faqat fon saqlab qolingan)
        "theme": {
            "font": get("app_font", "Inter"),
        },
        # Maktab (faqat zarurki — koordinatalar mobilga kerak emas, faqat server tekshiradi)
        "school_name": school.name if school else "Maktab",
        "logo_url": f"/admin/static/img/logo.png?v={get('logo_version', '1')}"
    }


# ── Layout (mobil bo'limlar) ─────────────────────────────────────────────────

def get_layout() -> dict:
    """
    Mobil ilovaning bo'limlari va versiyanini qaytaradi.
    Mobil ilova bu versiyani cache bilan solishtiradi.
    """
    layout = AppLayout.query.first()
    if layout is None:
        return {"version": 0, "sections": _default_sections()}
    return layout.to_dict()


def set_layout(sections: list):
    """Bo'limlar ro'yxatini yangilaydi."""
    layout = AppLayout.query.first()
    if layout is None:
        layout = AppLayout()
        db.session.add(layout)
    layout.sections = sections
    db.session.commit()


def _default_sections() -> list:
    """Standart mobil bo'limlar — yangi loyiha uchun boshlang'ich holat."""
    return [
        {
            "id":      "home",
            "label":   "Bosh sahifa",
            "icon":    "home",
            "order":   0,
            "widgets": ["checkin_card", "status_card", "today_info"]
        },
        {
            "id":      "history",
            "label":   "Tarix",
            "icon":    "history",
            "order":   1,
            "widgets": ["attendance_list"]
        },
        {
            "id":      "leave",
            "label":   "Ariza",
            "icon":    "document",
            "order":   2,
            "widgets": ["leave_form"]
        },
        {
            "id":      "lessons",
            "label":   "Darslarim",
            "icon":    "lessons",
            "order":   3,
            "widgets": ["lessons_list"]
        },
    ]


# ── Tarjimalar ───────────────────────────────────────────────────────────────

def get_translations(lang: str = "uz") -> dict:
    """
    Berilgan tildagi tarjimalarni qaytaradi.
    Topilmagan kalitlar uchun 'uz' tilidagi qiymat ishlatiladi.
    """
    # Avval standart (uz) ni yuklaymiz
    base = {t.key: t.text for t in Translation.query.filter_by(lang_code="uz").all()}

    # Keyin so'ralgan tilni ustiga qo'yamiz (merge)
    if lang != "uz":
        overlay = {t.key: t.text for t in Translation.query.filter_by(lang_code=lang).all()}
        base.update(overlay)

    return base


# ── Boshlang'ich sozlamalar ──────────────────────────────────────────────────

def ensure_defaults():
    """
    DEFAULT_CONFIG dagi barcha kalitlar DBda mavjudligini tekshiradi.
    Mavjud bo'lmasa yangi yaratadi (mavjud qiymatlarni o'zgartirmaydi).

    app.py da birinchi ishga tushganda chaqiriladi.
    """
    changed = False
    for key, (default_val, description) in DEFAULT_CONFIG.items():
        if AppConfig.query.get(key) is None:
            db.session.add(AppConfig(key=key, value=default_val, description=description))
            changed = True

    # Standart layout ham yo'q bo'lsa yaratamiz
    if AppLayout.query.first() is None:
        layout = AppLayout()
        layout._sections = __import__("json").dumps(
            _default_sections(), ensure_ascii=False
        )
        db.session.add(layout)
        changed = True

    if changed:
        db.session.commit()
