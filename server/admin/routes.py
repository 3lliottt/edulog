"""
admin/routes.py
===============
Admin web panel — brauzer orqali boshqarish.

Sahifalar:
  GET  /admin/              → Dashboard (umumiy statistika)
  GET  /admin/monitoring    → Real-vaqt monitoring (polling)
  GET  /admin/teachers      → O'qituvchilar ro'yxati
  GET  /admin/teachers/add  → Yangi o'qituvchi qo'shish
  POST /admin/teachers/add
  GET  /admin/teachers/<id>/edit
  POST /admin/teachers/<id>/edit
  POST /admin/teachers/<id>/toggle   → Faol/bloklash
  GET  /admin/settings      → Maktab va sozlamalar
  POST /admin/settings/school
  POST /admin/settings/config
  GET  /admin/leave-requests → Arizalar
  POST /admin/leave-requests/<id>/review
  GET  /admin/reports       → Hisobotlar
"""

import datetime
from functools import wraps
from flask import (Blueprint, render_template, redirect, url_for,
                   flash, request, jsonify)
from flask_login import login_required, current_user

from db import db
from db.auth_models import User
from db.school_models import SchoolInfo
from db.attendance_models import (
    TeacherAttendance, ZoneEvent, LeaveRequest, Notification
)
from db.config_models import AppConfig, AppLayout
from db.student_models import ClassGroup, Student, Subject
from db.schedule_models import BellSchedule, Holiday, LessonSchedule, Substitution
import modules.config as cfg_module
import openpyxl

admin_bp = Blueprint("admin", __name__, template_folder="templates", static_folder="static")


# ── Decorator ────────────────────────────────────────────────────────────────

def admin_required(f):
    """Faqat admin va super_admin uchun."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth_web.login"))
        if current_user.role not in ("admin", "super_admin"):
            flash("Bu sahifaga kirish uchun admin huquqi kerak.", "danger")
            return redirect(url_for("auth_web.login"))
        return f(*args, **kwargs)
    return decorated


# ── Dashboard ─────────────────────────────────────────────────────────────────

@admin_bp.route("/")
@login_required
@admin_required
def dashboard():
    today          = datetime.date.today()
    total          = User.query.filter_by(role="teacher", is_active=True).count()
    att_today      = TeacherAttendance.query.filter_by(date=today).all()
    checked_in     = sum(1 for a in att_today if a.check_in_time)
    active_now     = sum(1 for a in att_today if a.is_currently_active)
    late_today     = sum(1 for a in att_today if a.late_reason)
    finished_today = sum(1 for a in att_today if a.check_out_time)
    not_arrived    = total - checked_in
    unread_notifs  = Notification.query.filter_by(is_read=False).count()

    return render_template("admin/dashboard.html",
        total=total, checked_in=checked_in, active_now=active_now,
        late_today=late_today, finished_today=finished_today,
        not_arrived=not_arrived, today=today,
        unread_notifs=unread_notifs,
    )


# ── Monitoring ────────────────────────────────────────────────────────────────

@admin_bp.route("/monitoring")
@login_required
@admin_required
def monitoring():
    """Real-time monitoring sahifasi. Ma'lumotlar AJAX polling bilan yangilanadi."""
    return render_template("admin/monitoring.html")


@admin_bp.route("/monitoring/data")
@login_required
@admin_required
def monitoring_data():
    """AJAX uchun: barcha o'qituvchilar holati JSON."""
    today    = datetime.date.today()
    teachers = User.query.filter_by(role="teacher", is_active=True).order_by(User.full_name).all()
    att_map  = {a.teacher_id: a for a in TeacherAttendance.query.filter_by(date=today).all()}

    result = []
    for t in teachers:
        a = att_map.get(t.id)
        result.append({
            "id":                     t.id,
            "full_name":              t.full_name,
            "work_start":             t.work_start,
            "work_end":               t.work_end,
            "status":                 a.status_label if a else "not_checked_in",
            "check_in":               a.check_in_time.strftime("%H:%M") if a and a.check_in_time else None,
            "check_out":              a.check_out_time.strftime("%H:%M") if a and a.check_out_time else None,
            "method":                 a.check_in_method if a else None,
            "late":                   bool(a and a.late_reason),
            # v2: yangi ma'lumotlar
            "early_checkout_minutes": a.early_checkout_minutes if a else None,
            "excuse_reason":          a.excuse_reason if a else None,
        })
    return jsonify({"teachers": result, "updated_at": datetime.datetime.now().strftime("%H:%M:%S")})


# ── O'qituvchilar ─────────────────────────────────────────────────────────────

@admin_bp.route("/teachers")
@login_required
@admin_required
def teachers():
    q = request.args.get("q", "")
    query = User.query.filter_by(role="teacher")
    if q:
        query = query.filter(
            (User.full_name.ilike(f"%{q}%")) | (User.username.ilike(f"%{q}%"))
        )
    all_teachers = query.order_by(User.full_name).all()
    return render_template("admin/teachers.html", teachers=all_teachers, q=q)


@admin_bp.route("/teachers/add", methods=["GET", "POST"])
@login_required
@admin_required
def add_teacher():
    if request.method == "POST":
        username  = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        password  = request.form.get("password", "").strip()
        work_start = request.form.get("work_start", "08:00")
        work_end   = request.form.get("work_end", "17:00")
        grace      = int(request.form.get("grace_minutes", 15))

        if not username or not full_name or not password:
            flash("Barcha majburiy maydonlarni to'ldiring.", "danger")
            return redirect(url_for("admin.add_teacher"))

        if User.query.filter_by(username=username).first():
            flash(f"'{username}' username allaqachon mavjud.", "danger")
            return redirect(url_for("admin.add_teacher"))

        user = User(
            username=username, full_name=full_name, role="teacher",
            work_start=work_start, work_end=work_end,
            grace_minutes=grace, is_active=True,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash(f"✅ '{full_name}' qo'shildi.", "success")
        return redirect(url_for("admin.teachers"))

    return render_template("admin/teacher_form.html", teacher=None)


@admin_bp.route("/teachers/<int:uid>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def edit_teacher(uid):
    user = User.query.filter_by(id=uid, role="teacher").first_or_404()
    if request.method == "POST":
        user.full_name    = request.form.get("full_name", user.full_name).strip()
        user.work_start   = request.form.get("work_start", user.work_start)
        user.work_end     = request.form.get("work_end", user.work_end)
        user.grace_minutes = int(request.form.get("grace_minutes", user.grace_minutes))
        user.is_active    = "is_active" in request.form
        new_pw = request.form.get("password", "").strip()
        if new_pw:
            user.set_password(new_pw)
        db.session.commit()
        flash("✅ Ma'lumotlar yangilandi.", "success")
        return redirect(url_for("admin.teachers"))
    return render_template("admin/teacher_form.html", teacher=user)


@admin_bp.route("/teachers/<int:uid>/logs")
@login_required
@admin_required
def teacher_logs(uid):
    """Tanlangan o'qituvchining GPS (Heartbeat) loglarini ko'rsatish."""
    from db.attendance_models import HeartbeatLog
    user = User.query.filter_by(id=uid, role="teacher").first_or_404()
    
    # Oxirgi 1000 ta logni ko'rsatamiz (yoki pagination qilish mumkin)
    logs = HeartbeatLog.query.filter_by(teacher_id=uid).order_by(HeartbeatLog.timestamp.desc()).limit(1000).all()
    
    return render_template("admin/teacher_logs.html", teacher=user, logs=logs)


@admin_bp.route("/teachers/<int:uid>/toggle", methods=["POST"])
@login_required
@admin_required
def toggle_teacher(uid):
    user = User.query.get_or_404(uid)
    user.is_active = not user.is_active
    db.session.commit()
    state = "faollashtirildi" if user.is_active else "bloklandi"
    flash(f"✅ {user.full_name} {state}.", "success")
    return redirect(url_for("admin.teachers"))


# ── Sozlamalar ────────────────────────────────────────────────────────────────

@admin_bp.route("/settings")
@login_required
@admin_required
def settings():
    school  = SchoolInfo.query.first()
    configs = AppConfig.query.order_by(AppConfig.key).all()
    layout  = AppLayout.query.first()
    return render_template("admin/settings.html",
        school=school, configs=configs, layout=layout
    )


@admin_bp.route("/settings/school", methods=["POST"])
@login_required
@admin_required
def save_school():
    school = SchoolInfo.query.first()
    if school is None:
        school = SchoolInfo()
        db.session.add(school)

    school.name       = request.form.get("name", "").strip()
    school.address    = request.form.get("address", "").strip()
    school.latitude   = float(request.form.get("latitude", 41.2995))
    school.longitude  = float(request.form.get("longitude", 69.2401))
    school.geo_radius = int(request.form.get("geo_radius", 200))
    school.wifi_radius= int(request.form.get("wifi_radius", 600))
    # SSID lar vergul yoki yangi qator bilan ajratilgan
    raw = request.form.get("wifi_ssids", "")
    school.wifi_ssids = [s.strip() for s in raw.replace(",", "\n").split("\n") if s.strip()]

    db.session.commit()
    flash("✅ Maktab ma'lumotlari saqlandi.", "success")
    return redirect(url_for("admin.settings"))


@admin_bp.route("/settings/logo", methods=["POST"])
@login_required
@admin_required
def save_logo():
    import os
    from werkzeug.utils import secure_filename
    
    if 'logo' not in request.files:
        flash("Fayl tanlanmadi", "danger")
        return redirect(url_for("admin.settings"))
        
    file = request.files['logo']
    if file.filename == '':
        flash("Fayl tanlanmadi", "danger")
        return redirect(url_for("admin.settings"))
        
    if file and file.filename.lower().endswith('.png'):
        static_dir = os.path.join(os.path.dirname(__file__), 'static', 'img')
        os.makedirs(static_dir, exist_ok=True)
        file_path = os.path.join(static_dir, 'logo.png')
        file.save(file_path)
        
        # Update logo_version in DB to bust cache
        version_cfg = AppConfig.query.filter_by(key="logo_version").first()
        if not version_cfg:
            version_cfg = AppConfig(key="logo_version", value="1", description="Logo version")
            db.session.add(version_cfg)
        else:
            version_cfg.value = str(int(version_cfg.value) + 1)
        db.session.commit()
        
        flash("✅ Dastur logotipi muvaffaqiyatli yangilandi!", "success")
    else:
        flash("Faqat PNG formatdagi rasmlar qabul qilinadi", "danger")
        
    return redirect(url_for("admin.settings"))

@admin_bp.route("/settings/config", methods=["POST"])
@login_required
@admin_required
def save_config():
    """AppConfig jadvalidagi kalitlarni yangilaydi."""
    for key, value in request.form.items():
        if key.startswith("_"):   # CSRF va boshqa yashirin maydonlar
            continue
        cfg_module.set(key, value)
    flash("✅ Sozlamalar saqlandi.", "success")
    return redirect(url_for("admin.settings"))


@admin_bp.route("/settings/danger_reset", methods=["POST"])
@login_required
@admin_required
def danger_reset():
    """Barcha ma'lumotlarni o'chirish va standart holatga qaytarish."""
    try:
        # 1. Barcha davomat va loglarni o'chirish
        TeacherAttendance.query.delete()
        ZoneEvent.query.delete()
        LeaveRequest.query.delete()
        Notification.query.delete()

        # 2. O'qituvchilarni standart holatga qaytarish
        teachers = User.query.filter_by(role="teacher").all()
        for t in teachers:
            t.work_start = "08:00"
            t.work_end = "17:00"
            t.grace_minutes = 15
            t.is_active = True

        # 3. Sozlamalarni tozalash va defaultlarni chaqirish
        AppConfig.query.delete()
        AppLayout.query.delete()
        # Tarjimalarni o'chirmaymiz yoki ularni ham o'chirsa bo'ladi. Hozircha config larni o'chirdik.
        
        db.session.commit()

        # Default ma'lumotlarni qayta yaratish
        cfg_module.ensure_defaults()

        flash("✅ Barcha ma'lumotlar o'chirildi va standart holatga qaytarildi!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"❌ Xatolik yuz berdi: {str(e)}", "danger")

    return redirect(url_for("admin.settings"))


# ── Arizalar ──────────────────────────────────────────────────────────────────

@admin_bp.route("/leave-requests")
@login_required
@admin_required
def leave_requests():
    status = request.args.get("status", "pending")
    reqs   = LeaveRequest.query.filter_by(status=status) \
        .order_by(LeaveRequest.created_at.desc()).all()
    # O'qituvchi ismini biriktirish
    uid_map = {u.id: u.full_name for u in User.query.filter_by(role="teacher").all()}
    return render_template("admin/leave_requests.html",
        requests=reqs, uid_map=uid_map, status=status
    )


@admin_bp.route("/leave-requests/<int:req_id>/review", methods=["POST"])
@login_required
@admin_required
def review_leave(req_id):
    req    = LeaveRequest.query.get_or_404(req_id)
    action = request.form.get("action")   # 'approve' | 'reject'
    note   = request.form.get("note", "").strip()

    req.status      = "approved" if action == "approve" else "rejected"
    req.reviewed_by = current_user.id
    req.reviewed_at = datetime.datetime.utcnow()
    req.admin_note  = note

    db.session.commit()
    flash(f"✅ Ariza {'tasdiqlandi' if req.status == 'approved' else 'rad etildi'}.", "success")
    return redirect(url_for("admin.leave_requests"))


# ── Hisobotlar ────────────────────────────────────────────────────────────────

@admin_bp.route("/reports")
@login_required
@admin_required
def reports():
    from_s = request.args.get("from", (datetime.date.today() - datetime.timedelta(days=7)).isoformat())
    to_s   = request.args.get("to", datetime.date.today().isoformat())
    fd     = datetime.date.fromisoformat(from_s)
    td     = datetime.date.fromisoformat(to_s)

    att = TeacherAttendance.query.filter(
        TeacherAttendance.date >= fd,
        TeacherAttendance.date <= td,
    ).order_by(TeacherAttendance.date.desc()).all()

    uid_map = {u.id: u.full_name for u in User.query.filter_by(role="teacher").all()}
    return render_template("admin/reports.html",
        att=att, uid_map=uid_map, from_date=from_s, to_date=to_s
    )

# ── O'quvchilar va Sinflar ───────────────────────────────────────────────────

@admin_bp.route("/students", methods=["GET", "POST"])
@login_required
@admin_required
def students():
    if request.method == "POST":
        # Handle Excel import
        if "excel_file" in request.files:
            file = request.files["excel_file"]
            if file.filename.endswith('.xlsx'):
                try:
                    wb = openpyxl.load_workbook(file)
                    sheet = wb.active
                    count = 0
                    for row in sheet.iter_rows(min_row=2, values_only=True):
                        # Assuming Row: ClassName (e.g. 10-A), StudentName
                        if len(row) >= 2 and row[0] and row[1]:
                            class_name = str(row[0]).strip()
                            student_name = str(row[1]).strip()
                            
                            # Find or create class
                            cg = ClassGroup.query.filter_by(name=class_name).first()
                            if not cg:
                                cg = ClassGroup(name=class_name)
                                db.session.add(cg)
                                db.session.commit()
                            
                            # Add student
                            student = Student(class_id=cg.id, full_name=student_name)
                            db.session.add(student)
                            count += 1
                    db.session.commit()
                    flash(f"✅ {count} ta o'quvchi import qilindi.", "success")
                except Exception as e:
                    db.session.rollback()
                    flash(f"❌ Xatolik yuz berdi: {str(e)}", "danger")
            else:
                flash("Faqat .xlsx formatidagi fayllar qabul qilinadi.", "danger")
        return redirect(url_for("admin.students"))

    classes = ClassGroup.query.all()
    students_list = Student.query.all()
    # Map classes
    class_map = {c.id: c.name for c in classes}
    return render_template("admin/students.html", classes=classes, students=students_list, class_map=class_map)

# ── Dars jadvallari va Qo'ng'iroqlar ─────────────────────────────────────────

@admin_bp.route("/schedule", methods=["GET", "POST"])
@login_required
@admin_required
def schedule():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add_bell":
            lesson_number = int(request.form.get("lesson_number", 0))
            start_time = request.form.get("start_time")
            end_time = request.form.get("end_time")
            if not BellSchedule.query.filter_by(lesson_number=lesson_number).first():
                bs = BellSchedule(lesson_number=lesson_number, start_time=start_time, end_time=end_time)
                db.session.add(bs)
                db.session.commit()
                flash("✅ Qo'ng'iroq jadvali qo'shildi.", "success")
            else:
                flash("❌ Bu dars tartibi allaqachon mavjud.", "danger")
        
        elif action == "add_holiday":
            date = datetime.date.fromisoformat(request.form.get("date"))
            reason = request.form.get("reason", "")
            if not Holiday.query.filter_by(date=date).first():
                h = Holiday(date=date, reason=reason)
                db.session.add(h)
                db.session.commit()
                flash("✅ Bayram/Dam olish kuni qo'shildi.", "success")
            else:
                flash("❌ Bu sana allaqachon mavjud.", "danger")
                
        elif action == "add_lesson":
            day = int(request.form.get("day_of_week"))
            lesson = int(request.form.get("lesson_number"))
            cls_id = int(request.form.get("class_id"))
            sub_id = int(request.form.get("subject_id"))
            teacher_id = int(request.form.get("teacher_id"))
            
            ls = LessonSchedule(day_of_week=day, lesson_number=lesson, class_id=cls_id, subject_id=sub_id, teacher_id=teacher_id)
            db.session.add(ls)
            db.session.commit()
            flash("✅ Dars jadvalga qo'shildi.", "success")
            
        elif action == "add_subject":
            name = request.form.get("name", "").strip()
            if name and not Subject.query.filter_by(name=name).first():
                sub = Subject(name=name)
                db.session.add(sub)
                db.session.commit()
                flash("✅ Fan qo'shildi.", "success")

        return redirect(url_for("admin.schedule"))

    bells = BellSchedule.query.order_by(BellSchedule.lesson_number).all()
    holidays = Holiday.query.order_by(Holiday.date.desc()).all()
    lessons = LessonSchedule.query.all()
    classes = ClassGroup.query.all()
    subjects = Subject.query.all()
    teachers = User.query.filter_by(role="teacher").all()
    
    # helper maps
    cls_map = {c.id: c.name for c in classes}
    sub_map = {s.id: s.name for s in subjects}
    tch_map = {t.id: t.full_name for t in teachers}

    return render_template("admin/schedule.html", 
        bells=bells, holidays=holidays, lessons=lessons, 
        classes=classes, subjects=subjects, teachers=teachers,
        cls_map=cls_map, sub_map=sub_map, tch_map=tch_map)

# ── Zamenalar (Substitutions) ────────────────────────────────────────────────

@admin_bp.route("/substitutions", methods=["GET", "POST"])
@login_required
@admin_required
def substitutions():
    if request.method == "POST":
        date_str = request.form.get("date")
        ls_id = int(request.form.get("lesson_schedule_id"))
        orig_t_id = int(request.form.get("original_teacher_id"))
        sub_t_id = int(request.form.get("substitute_teacher_id"))
        
        date = datetime.date.fromisoformat(date_str)
        sub = Substitution(date=date, lesson_schedule_id=ls_id, original_teacher_id=orig_t_id, substitute_teacher_id=sub_t_id)
        db.session.add(sub)
        db.session.commit()
        
        # Here we would also push a notification to the substitute teacher
        notif = Notification(
            target_role="teacher",
            teacher_id=sub_t_id,
            notification_type="substitution",
            title="Sizga Zamena darsi tayinlandi!",
            message=f"{date_str} kuni dars o'tishingiz so'ralmoqda."
        )
        db.session.add(notif)
        db.session.commit()
        
        flash("✅ Zamena muvaffaqiyatli tayinlandi va xabar yuborildi.", "success")
        return redirect(url_for("admin.substitutions"))

    subs = Substitution.query.order_by(Substitution.date.desc()).all()
    lessons = LessonSchedule.query.all()
    teachers = User.query.filter_by(role="teacher").all()
    classes = ClassGroup.query.all()
    subjects = Subject.query.all()
    
    tch_map = {t.id: t.full_name for t in teachers}
    cls_map = {c.id: c.name for c in classes}
    sub_map = {s.id: s.name for s in subjects}

    return render_template("admin/substitutions.html", 
                           subs=subs, lessons=lessons, teachers=teachers,
                           tch_map=tch_map, cls_map=cls_map, sub_map=sub_map)

