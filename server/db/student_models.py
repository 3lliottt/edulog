"""
db/student_models.py
====================
DB: school.db
O'quvchilar, Sinflar va Fanlar jadvallari.
"""

from db import db
import datetime

class ClassGroup(db.Model):
    __bind_key__ = "school"
    __tablename__ = "class_groups"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True) # e.g. "10-A"
    grade = db.Column(db.Integer) # e.g. 10
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "grade": self.grade
        }

class Student(db.Model):
    __bind_key__ = "school"
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    class_id = db.Column(db.Integer, nullable=False, index=True)
    full_name = db.Column(db.String(150), nullable=False)
    rfid_card = db.Column(db.String(100), unique=True, nullable=True) # just in case for future
    is_active = db.Column(db.Boolean, default=True)

    def to_dict(self):
        return {
            "id": self.id,
            "class_id": self.class_id,
            "full_name": self.full_name,
            "rfid_card": self.rfid_card,
            "is_active": self.is_active
        }

class Subject(db.Model):
    __bind_key__ = "school"
    __tablename__ = "subjects"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False, unique=True)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name
        }
