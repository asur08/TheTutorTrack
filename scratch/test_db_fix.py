
import sys
import os

# Add the project root to sys.path
sys.path.append('/Users/lakshmi/Documents/GitHub/TutorTrack AI')

from app import create_app, db
from app.models.course import ClassSchedule
from sqlalchemy import cast, String

app = create_app()
with app.app_context():
    # Simulate the query that failed
    try:
        # Using the updated model (teacher_id is String)
        query = ClassSchedule.query.filter(ClassSchedule.teacher_id == 1)
        print("SQL for ClassSchedule.teacher_id == 1:")
        print(query.statement.compile(compile_kwargs={"literal_binds": True}))
        
        # Test if casting works (extra safety)
        query_cast = ClassSchedule.query.filter(db.cast(ClassSchedule.teacher_id, db.String) == '1')
        print("\nSQL with explicit cast:")
        print(query_cast.statement.compile(compile_kwargs={"literal_binds": True}))
        
    except Exception as e:
        print(f"Error during simulation: {e}")
