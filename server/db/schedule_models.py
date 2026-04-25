"""
db/schedule_models.py
=====================
DB: school.db
Dars jadvali, Qo'ng'iroqlar jadvali, Bayramlar va Zamenalar (Substitutions).
"""

from db import db
import datetime

class BellSchedule(db.Model):
    """Qo'ng'iroqlar jadvali (1-dars: 08:00 - 08:45)"""
    __bind_key__ = "school"
    __tablename__ = "bell_schedule"

    id = db.Column(db.Integer, primary_key=True)
    lesson_number = db.Column(db.Integer, nullable=False, unique=True) # 1, 2, 3...
    start_time = db.Column(db.String(5), nullable=False) # "08:00"
    end_time = db.Column(db.String(5), nullable=False)   # "08:45"

    def to_dict(self):
        return {
            "id": self.id,
            "lesson_number": self.lesson_number,
            "start_time": self.start_time,
            "end_time": self.end_time
        }

class Holiday(db.Model):
    """Dam olish va bayram kunlari"""
    __bind_key__ = "school"
    __tablename__ = "holidays"

    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False, unique=True)
    reason = db.Column(db.String(200))

    def to_dict(self):
        return {
            "id": self.id,
            "date": str(self.date),
            "reason": self.reason
        }

class LessonSchedule(db.Model):
    """Asosiy dars jadvali"""
    __bind_key__ = "school"
    __tablename__ = "lesson_schedule"

    id = db.Column(db.Integer, primary_key=True)
    day_of_week = db.Column(db.Integer, nullable=False) # 1=Dushanba, 7=Yakshanba
    lesson_number = db.Column(db.Integer, nullable=False) # 1, 2, 3
    class_id = db.Column(db.Integer, nullable=False)
    subject_id = db.Column(db.Integer, nullable=False)
    teacher_id = db.Column(db.Integer, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "day_of_week": self.day_of_week,
            "lesson_number": self.lesson_number,
            "class_id": self.class_id,
            "subject_id": self.subject_id,
            "teacher_id": self.teacher_id
        }

class Substitution(db.Model):
    """O'rinbosar o'qituvchilar (Zamena)"""
    __bind_key__ = "school"
    __tablename__ = "substitutions"

    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False, index=True)
    lesson_schedule_id = db.Column(db.Integer, nullable=False)
    original_teacher_id = db.Column(db.Integer, nullable=False)
    substitute_teacher_id = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "date": str(self.date),
            "lesson_schedule_id": self.lesson_schedule_id,
            "original_teacher_id": self.original_teacher_id,
            "substitute_teacher_id": self.substitute_teacher_id
        }
