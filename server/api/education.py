"""
api/education.py
================
Mobil ilova uchun darslar va o'quvchilar davomati API-si.
"""

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
import datetime

from db import db
from db.student_models import ClassGroup, Student, Subject
from db.schedule_models import BellSchedule, Holiday, LessonSchedule, Substitution
from db.attendance_models import StudentAttendance

edu_api = Blueprint("education", __name__)

@edu_api.route("/schedule/today", methods=["GET"])
@jwt_required()
def today_schedule():
    """Bugungi darslar ro'yxati (zamena bo'lsa uni ham qo'shadi/almashtiradi)."""
    user_id = int(get_jwt_identity())
    today = datetime.date.today()
    
    # Check if today is a holiday
    holiday = Holiday.query.filter_by(date=today).first()
    if holiday:
        return jsonify({"success": True, "holiday": True, "reason": holiday.reason, "lessons": []})

    day_of_week = today.isoweekday() # 1=Mon, 7=Sun

    # 1. Asl darslar
    original_lessons = LessonSchedule.query.filter_by(day_of_week=day_of_week, teacher_id=user_id).all()
    
    # 2. Boshqa o'qituvchilar o'rniga berilgan Zamenalar (substitutions)
    subs_for_me = Substitution.query.filter_by(date=today, substitute_teacher_id=user_id).all()
    subs_ls_ids = [s.lesson_schedule_id for s in subs_for_me]
    substituted_lessons = LessonSchedule.query.filter(LessonSchedule.id.in_(subs_ls_ids)).all() if subs_ls_ids else []

    # 3. Meni o'rnimga boshqasi kiradigan darslar (ularni olib tashlaymiz)
    my_absences = Substitution.query.filter_by(date=today, original_teacher_id=user_id).all()
    absent_ls_ids = [s.lesson_schedule_id for s in my_absences]

    final_lessons = []
    
    # Add original lessons if not absent
    for ls in original_lessons:
        if ls.id not in absent_ls_ids:
            final_lessons.append(ls)
            
    # Add substituted lessons
    final_lessons.extend(substituted_lessons)

    # Sort by lesson number
    final_lessons.sort(key=lambda x: x.lesson_number)

    # Prepare response
    result = []
    bells = {b.lesson_number: b for b in BellSchedule.query.all()}
    
    for ls in final_lessons:
        cls = ClassGroup.query.get(ls.class_id)
        sub = Subject.query.get(ls.subject_id)
        bell = bells.get(ls.lesson_number)
        
        result.append({
            "lesson_schedule_id": ls.id,
            "lesson_number": ls.lesson_number,
            "class_id": ls.class_id,
            "class_name": cls.name if cls else "?",
            "subject_name": sub.name if sub else "?",
            "start_time": bell.start_time if bell else "00:00",
            "end_time": bell.end_time if bell else "00:00"
        })

    return jsonify({"success": True, "holiday": False, "lessons": result})


@edu_api.route("/class/<int:class_id>/students", methods=["GET"])
@jwt_required()
def class_students(class_id):
    """Sinfdagi o'quvchilar ro'yxati."""
    students = Student.query.filter_by(class_id=class_id, is_active=True).order_by(Student.full_name).all()
    return jsonify({
        "success": True,
        "students": [{"id": s.id, "full_name": s.full_name} for s in students]
    })


@edu_api.route("/attendance", methods=["POST"])
@jwt_required()
def mark_attendance():
    """
    O'quvchilar davomatini saqlash.
    Kutilayotgan data:
    {
       "lesson_schedule_id": 1,
       "date": "2026-04-24",
       "attendance_data": [
           {"student_id": 1, "status": "present"},
           {"student_id": 2, "status": "absent"},
           {"student_id": 3, "status": "late"}
       ]
    }
    """
    user_id = int(get_jwt_identity())
    data = request.json
    
    ls_id = data.get("lesson_schedule_id")
    date_str = data.get("date")
    att_data = data.get("attendance_data", [])

    if not ls_id or not date_str:
        return jsonify({"success": False, "message": "Ma'lumot to'liq emas"}), 400
        
    date_obj = datetime.date.fromisoformat(date_str)

    # O'chiramiz va boshqatdan yozamiz (agar oldin kiritilgan bo'lsa)
    StudentAttendance.query.filter_by(lesson_schedule_id=ls_id, date=date_obj).delete()

    count = 0
    for item in att_data:
        s_id = item.get("student_id")
        status = item.get("status", "present")
        
        sa = StudentAttendance(
            student_id=s_id, 
            lesson_schedule_id=ls_id, 
            date=date_obj, 
            status=status,
            marked_by_teacher_id=user_id
        )
        db.session.add(sa)
        count += 1

    db.session.commit()
    
    return jsonify({"success": True, "message": f"{count} ta o'quvchi davomati saqlandi."})
