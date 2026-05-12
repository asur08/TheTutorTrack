
import sys
import os

# Add the project root to sys.path
sys.path.append('/Users/lakshmi/Documents/GitHub/TutorTrack AI')

from app import create_app, db
from sqlalchemy import text

app = create_app()
with app.app_context():
    print("--- RAW USERS ---")
    try:
        result = db.session.execute(text("SELECT id, username FROM users")).fetchall()
        for row in result:
            print(f"ID: {row[0]} (Type: {type(row[0])}), Email: {row[1]}")
    except Exception as e:
        print(f"Error fetching users: {e}")

    print("\n--- RAW CLASS SCHEDULE ---")
    try:
        result = db.session.execute(text("SELECT teacher_id, title FROM class_schedule LIMIT 5")).fetchall()
        for row in result:
            print(f"TeacherID: {row[0]} (Type: {type(row[0])}), Title: {row[1]}")
    except Exception as e:
        print(f"Error fetching schedules: {e}")
        
    print("\n--- RAW COURSE CLASSES ---")
    try:
        result = db.session.execute(text("SELECT user_id, subject FROM course_classes LIMIT 5")).fetchall()
        for row in result:
            print(f"UserID: {row[0]} (Type: {type(row[0])}), Subject: {row[1]}")
    except Exception as e:
        print(f"Error fetching course classes: {e}")
