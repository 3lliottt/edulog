"""
db/attendance_models.py
=======================
DB: attendance.db
O'qituvchilarning kelish/ketish, zona hodisalari, arizalar va bildirishnomalar.

Tablitsalar:
  teacher_attendance  → Kunlik kelish/ketish yozuvi
  zone_events         → Maktab zonasidan chiqish/kirish hodisalari
  leave_requests      → Ustoz arizalari (kelmay qolish sababi)
  notifications       → Admin uchun bildirishnomalar

Yangi ustunlar (v2):
  TeacherAttendance.early_checkout_minutes  → Erta ketish minutlari (ish tugashiga qancha qolgan)
  TeacherAttendance.excuse_reason          → Ariza bilan kelishda sabab matni
"""

import datetime
from db import db


class TeacherAttendance(db.Model):
    """
    O'qituvchining kunlik davomat yozuvi.
    Har kunda har o'qituvchi uchun bitta yozuv.

    status_label qaytaradigan qiymatlar:
      'not_checked_in'  → Hali kelmagan
      'active'          → Kelgan, faol (oxirgi heartbeat 12 daqiqadan kam)
      'inactive'        → Kelgan, lekin heartbeat to'xtagan
      'finished'        → Ishni tugatgan (check_out_time bor)
    """

    __bind_key__ = "attendance"
    __tablename__ = "teacher_attendance"

    id                  = db.Column(db.Integer, primary_key=True)
    teacher_id          = db.Column(db.Integer, nullable=False, index=True)
    date                = db.Column(db.Date, nullable=False, index=True)
    check_in_time            = db.Column(db.DateTime)                 # Kelgan vaqt (UTC)
    check_out_time           = db.Column(db.DateTime)                 # Ketgan vaqt (UTC)
    check_in_method          = db.Column(db.String(10))               # 'geo' | 'wifi' | 'excuse'
    check_out_method         = db.Column(db.String(10))               # 'manual' | 'auto'
    late_reason              = db.Column(db.Text)                     # Kechikish sababi
    last_heartbeat           = db.Column(db.DateTime)                 # Oxirgi signal vaqti
    # v2 yangi ustunlar:
    early_checkout_minutes   = db.Column(db.Integer)                  # Erta ketish (minutlarda), NULL = o'z vaqtida yoki hali ketmagan
    excuse_reason            = db.Column(db.Text)                     # Ariza bilan kelishda sabab matni

    # ── Computed properties ──────────────────────────────────────────
    @property
    def is_currently_active(self) -> bool:
        """Oxirgi 12 daqiqada heartbeat kelib turganmi."""
        if self.check_out_time:
            return False
        if self.last_heartbeat is None:
            return False
        delta = (datetime.datetime.utcnow() - self.last_heartbeat).total_seconds() / 60
        return delta <= 12

    @property
    def status_label(self) -> str:
        if self.check_out_time:
            # Erta ketganmi?
            if self.early_checkout_minutes and self.early_checkout_minutes > 0:
                return "early_checkout"
            return "finished"
        if not self.check_in_time:
            return "not_checked_in"
        return "active" if self.is_currently_active else "inactive"

    def to_dict(self) -> dict:
        def fmt(dt):
            return dt.isoformat() if dt else None

        return {
            "id":                      self.id,
            "teacher_id":              self.teacher_id,
            "date":                    str(self.date),
            "check_in_time":           fmt(self.check_in_time),
            "check_out_time":          fmt(self.check_out_time),
            "check_in_method":         self.check_in_method,
            "check_out_method":        self.check_out_method,
            "late_reason":             self.late_reason,
            "last_heartbeat":          fmt(self.last_heartbeat),
            "status":                  self.status_label,
            # v2:
            "early_checkout_minutes":  self.early_checkout_minutes,
            "excuse_reason":           self.excuse_reason,
        }

    def __repr__(self):
        return f"<Attendance teacher={self.teacher_id} date={self.date} status={self.status_label}>"


class ZoneEvent(db.Model):
    """
    Maktab zonasidan chiqish yoki qayta kirish hodisasi.

    event_type:
      'exit'   → Ustoz zonadan chiqdi
      'enter'  → Ustoz zonaga qaytdi

    Bu jadvaldagi har bir yozuv admin bildirishnomasi bilan birga yaratiladi.
    """

    __bind_key__ = "attendance"
    __tablename__ = "zone_events"

    id             = db.Column(db.Integer, primary_key=True)
    teacher_id     = db.Column(db.Integer, nullable=False, index=True)
    event_type     = db.Column(db.String(10), nullable=False)   # 'exit' | 'enter'
    timestamp      = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    latitude       = db.Column(db.Float)
    longitude      = db.Column(db.Float)
    distance_m     = db.Column(db.Float)                        # Maktabdan masofasi
    notified_admin = db.Column(db.Boolean, default=False)       # Admin xabardor qilindimi

    def to_dict(self) -> dict:
        return {
            "id":             self.id,
            "teacher_id":     self.teacher_id,
            "event_type":     self.event_type,
            "timestamp":      self.timestamp.isoformat() if self.timestamp else None,
            "latitude":       self.latitude,
            "longitude":      self.longitude,
            "distance_m":     self.distance_m,
        }

    def __repr__(self):
        return f"<ZoneEvent teacher={self.teacher_id} type={self.event_type} at={self.timestamp}>"


class LeaveRequest(db.Model):
    """
    Ustoz arizasi — kelmay qolish yoki erta ketish sababi.

    status:
      'pending'   → Ko'rilmagan
      'approved'  → Tasdiqlangan
      'rejected'  → Rad etilgan
    """

    __bind_key__ = "attendance"
    __tablename__ = "leave_requests"

    id           = db.Column(db.Integer, primary_key=True)
    teacher_id   = db.Column(db.Integer, nullable=False, index=True)
    date         = db.Column(db.Date, nullable=False)
    reason       = db.Column(db.Text, nullable=False)
    status       = db.Column(db.String(10), default="pending")    # pending | approved | rejected
    created_at   = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    reviewed_by  = db.Column(db.Integer)                          # Admin user_id
    reviewed_at  = db.Column(db.DateTime)
    admin_note   = db.Column(db.Text)                             # Admin javobi

    def to_dict(self) -> dict:
        return {
            "id":          self.id,
            "teacher_id":  self.teacher_id,
            "date":        str(self.date),
            "reason":      self.reason,
            "status":      self.status,
            "created_at":  self.created_at.isoformat() if self.created_at else None,
            "reviewed_by": self.reviewed_by,
            "admin_note":  self.admin_note,
        }

    def __repr__(self):
        return f"<LeaveRequest teacher={self.teacher_id} date={self.date} status={self.status}>"


class Notification(db.Model):
    """
    Admin uchun real-vaqt bildirishnomalar.
    Polling orqali mobil admin ilovasiga yetkaziladi.

    notification_type:
      'zone_exit'   → Ustoz zonadan chiqdi
      'zone_enter'  → Ustoz zonaga qaytdi
      'late'        → Ustoz kechikib keldi
      'absent'      → Ustoz kelmadi (kun tugashiga yaqin)
      'leave'       → Ariza yuborildi
    """

    __bind_key__ = "attendance"
    __tablename__ = "notifications"

    id                = db.Column(db.Integer, primary_key=True)
    target_role       = db.Column(db.String(20), default="admin")   # kim uchun
    notification_type = db.Column(db.String(20), nullable=False)
    teacher_id        = db.Column(db.Integer)
    title             = db.Column(db.String(200))
    message           = db.Column(db.Text, nullable=False)
    is_read           = db.Column(db.Boolean, default=False)
    created_at        = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "id":         self.id,
            "type":       self.notification_type,
            "teacher_id": self.teacher_id,
            "title":      self.title,
            "message":    self.message,
            "is_read":    self.is_read,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self):
        return f"<Notification type={self.notification_type} read={self.is_read}>"


class HeartbeatLog(db.Model):
    """
    Fon rejimida har 30 soniyada olinadigan GPS koordinatalari.
    Admin panelda kuzatish uchun.
    """

    __bind_key__ = "attendance"
    __tablename__ = "heartbeat_logs"

    id         = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, nullable=False, index=True)
    timestamp  = db.Column(db.DateTime, default=datetime.datetime.utcnow, index=True)
    latitude   = db.Column(db.Float)
    longitude  = db.Column(db.Float)
    in_zone    = db.Column(db.Boolean, default=False)
    distance_m = db.Column(db.Float)

    def to_dict(self) -> dict:
        return {
            "id":         self.id,
            "teacher_id": self.teacher_id,
            "timestamp":  self.timestamp.isoformat() if self.timestamp else None,
            "latitude":   self.latitude,
            "longitude":  self.longitude,
            "in_zone":    self.in_zone,
            "distance_m": self.distance_m
        }

    def __repr__(self):
        return f"<HeartbeatLog teacher={self.teacher_id} zone={self.in_zone} at={self.timestamp}>"

class StudentAttendance(db.Model):
    """
    O'quvchilarning har bir dars bo'yicha davomati.
    status: 'present', 'absent', 'late'
    """
    __bind_key__ = "attendance"
    __tablename__ = "student_attendance"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, nullable=False, index=True)
    lesson_schedule_id = db.Column(db.Integer, nullable=False, index=True)
    date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="present")
    marked_by_teacher_id = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "lesson_schedule_id": self.lesson_schedule_id,
            "date": str(self.date),
            "status": self.status,
            "marked_by_teacher_id": self.marked_by_teacher_id
        }

