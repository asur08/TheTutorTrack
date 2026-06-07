import sys
import os

# Ensure the app context is loaded correctly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import User, CourseClass
app = create_app()

def seed_dashboard_data():
    with app.app_context():
        db.create_all()

        teacher = User.query.filter_by(username='teacher_demo@example.com').first()
        if not teacher:
            print("Creating teacher_demo@example.com user...")
            teacher = User(
                username='teacher_demo@example.com', 
                password_hash=generate_password_hash('password123', method='pbkdf2:sha256'), 
                role='teacher',
                is_verified=True,
                is_approved=True,
                ai_credits=10,
                plan_type='enterprise'
            )
            db.session.add(teacher)
            db.session.commit()
        else:
            teacher.is_verified = True
            teacher.is_approved = True
            teacher.ai_credits = 10
            teacher.plan_type = 'enterprise'
            db.session.commit()
        
        teacher_id = teacher.id

        # Create a course if not exists
        course = CourseClass.query.filter_by(user_id=teacher_id).first()
        if not course:
            print("Creating default course...")
            course = CourseClass(grade_level=12, subject='Mathematics', user_id=teacher_id)
            db.session.add(course)
            db.session.commit()

        print(f"Successfully seeded database. Teacher ID: {teacher_id}, Course ID: {course.id}")

if __name__ == '__main__':
    seed_dashboard_data()
