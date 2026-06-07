
import os
import sys
from datetime import date

# Ensure the app context is loaded correctly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app, db
from app.models import User, CourseClass, Batch, StudentProfile, ClassSession
from werkzeug.security import generate_password_hash

def seed_lesson():
    app = create_app()
    with app.app_context():
        db.create_all()
        # 1. Create a Teacher (if not exists)
        teacher = User.query.filter_by(username='teacher@test.com').first()
        if not teacher:
            teacher = User(
                username='teacher@test.com',
                password_hash=generate_password_hash('password123'),
                role='teacher',
                display_name='Test Teacher',
                is_approved=True
            )
            db.session.add(teacher)
            db.session.flush()

        # 2. Create a Course
        course = CourseClass.query.filter_by(subject='Science', user_id=teacher.id).first()
        if not course:
            course = CourseClass(
                grade_level=10,
                subject='Science',
                user_id=teacher.id,
                monthly_fee=1000
            )
            db.session.add(course)
            db.session.flush()

        # 3. Create a Batch
        batch = Batch.query.filter_by(name='Morning Batch', course_class_id=course.id).first()
        if not batch:
            batch = Batch(
                name='Morning Batch',
                course_class_id=course.id
            )
            db.session.add(batch)
            db.session.flush()

        # 4. Create a Student User & Profile
        student_user = User.query.filter_by(username='student@test.com').first()
        if not student_user:
            student_user = User(
                username='student@test.com',
                password_hash=generate_password_hash('password123'),
                role='student',
                display_name='Test Student',
                is_approved=True,
                linked_teacher_id=teacher.id,
                linked_batch_id=batch.id
            )
            db.session.add(student_user)
            db.session.flush()

        student_profile = StudentProfile.query.filter_by(parent_id=student_user.id).first()
        if not student_profile:
            student_profile = StudentProfile(
                name='Test Student',
                batch_id=batch.id,
                parent_id=student_user.id,
                family_access_code='TESTFAMILY',
                account_status='active'
            )
            db.session.add(student_profile)
            db.session.flush()

        print(f"Student User ID: {student_user.id}")
        print(f"Student Profile ID: {student_profile.id}, parent_id: {student_profile.parent_id}")

        # 5. Create a Lesson (ClassSession)
        lesson = ClassSession.query.filter_by(batch_id=batch.id, label='Intro to Physics').first()
        if not lesson:
            lesson = ClassSession(
                batch_id=batch.id,
                label='Intro to Physics',
                date=date.today(),
                portion_notes='Basic concepts of motion and force.'
            )
            db.session.add(lesson)
            db.session.flush()

        db.session.commit()
        print(f"Seeded lesson with ID: {lesson.id}")
        
        all_users = User.query.all()
        print(f"DEBUG: All users in DB: {[(u.id, u.username) for u in all_users]}")
        
        # Verify
        student_count = User.query.filter_by(role='student').count()
        print(f"Total students in DB: {student_count}")
        return lesson.id

if __name__ == "__main__":
    seed_lesson()
