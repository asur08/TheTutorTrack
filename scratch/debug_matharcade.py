import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app, db
from app.models import User, CourseClass, TeacherCode
from flask import url_for

def run_debug():
    app = create_app({'TESTING': True, 'WTF_CSRF_ENABLED': False, 'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:'})
    
    with app.app_context():
        db.create_all()
        
        # 1. Insert matharcade user
        user = User(
            id=4,
            username="matharcade2025@gmail.com",
            password_hash="pbkdf2:sha256:1000000$9CHrt0b4xXLhP8RM$73767154144d88a96b98f93361fe946475e7470fee224956b0062e120661d8f5",
            role="teacher",
            is_verified=True,
            is_approved=True,
            is_suspended=False,
            account_status="active",
            referral_code="TCH-VQG8IQ",
            ai_credits=10,
            is_trial=True,
            has_completed_onboarding=False
        )
        db.session.add(user)
        
        # 2. Insert course class
        course = CourseClass(
            id=3,
            grade_level=8,
            subject="Math",
            user_id=4,
            monthly_fee=0,
            class_code="DNTNGC"
        )
        db.session.add(course)
        db.session.commit()
        
        # 3. Request dashboard via test client
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["_user_id"] = "4"
            
        print("Sending GET to /teacher/dashboard...")
        try:
            resp = client.get("/teacher/dashboard")
            print(f"Status Code: {resp.status_code}")
            print("Response text length:", len(resp.text))
            if resp.status_code == 500:
                print("--- Error Page Output ---")
                print(resp.text[:1000])
        except Exception as e:
            import traceback
            print("Exception raised:")
            traceback.print_exc()

if __name__ == "__main__":
    run_debug()
