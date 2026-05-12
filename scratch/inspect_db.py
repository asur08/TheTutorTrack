
import sys
import os

# Add the project root to sys.path
sys.path.append('/Users/lakshmi/Documents/GitHub/TutorTrack AI')

from app import create_app, db
from app.models.course import ClassSchedule, DashboardBatch
from app.models.user import User

app = create_app()
with app.app_context():
    print("--- Users ---")
    users = User.query.all()
    for u in users:
        print(f"ID: {u.id}, Email: {u.username}, Role: {u.role}")
        
    print("\n--- ClassSchedule ---")
    schedules = ClassSchedule.query.limit(10).all()
    for s in schedules:
        print(f"ID: {s.id}, TeacherID: {s.teacher_id}, Title: {s.title}")
        
    print("\n--- DashboardBatch ---")
    batches = DashboardBatch.query.all()
    for b in batches:
        print(f"ID: {b.id}, TeacherID: {b.teacher_id}, Name: {b.batch_name}")
