import sys
import os

# Ensure the app context is loaded correctly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app, db, User, Enrollment, FeeLedger, StudentProfile, TeacherCode

def purge_test_users():
    print("Starting test user purge...")
    
    SAFE_EMAILS = [
        "matharcade2025@gmail.com",
        "anandonit.92@gmail.com",
        "tutortrackerai@gmail.com"
    ]
    
    with app.app_context():
        # Find test users
        test_users = User.query.filter(
            db.or_(
                User.username.ilike('%test%'),
                User.username.ilike('%@example.com%')
            )
        ).all()
        
        users_to_delete = []
        for user in test_users:
            if user.username.lower() in SAFE_EMAILS:
                print(f"Skipping safe-listed user: {user.username}")
                continue
            if user.is_superadmin:
                print(f"Skipping superadmin user: {user.username}")
                continue
            users_to_delete.append(user)
            
        if not users_to_delete:
            print("No test users found to delete.")
            return

        print(f"Found {len(users_to_delete)} test users to delete.")
        
        # Hard delete process
        for user in users_to_delete:
            print(f"Deleting user: {user.username} (ID: {user.id})")
            
            # Manually delete related records that do not have cascade set in SQLAlchemy
            
            # Enrollments (user is a student)
            enrollments = Enrollment.query.filter_by(student_id=user.id).all()
            for e in enrollments:
                db.session.delete(e)
                
            # FeeLedgers (user is a student)
            fee_ledgers = FeeLedger.query.filter_by(student_id=user.id).all()
            for fl in fee_ledgers:
                db.session.delete(fl)
                

            # StudentProfiles (user is a parent or linked_teacher)
            parent_profiles = StudentProfile.query.filter_by(parent_id=user.id).all()
            for p in parent_profiles:
                # We can nullify parent_id or delete the profile. Let's delete the profile since it's a test user.
                db.session.delete(p)
                
            linked_profiles = User.query.filter_by(linked_teacher_id=user.id).all()
            for p in linked_profiles:
                p.linked_teacher_id = None
                
            # TeacherCodes (user is a teacher)
            teacher_codes = TeacherCode.query.filter_by(teacher_id=user.id).all()
            for tc in teacher_codes:
                db.session.delete(tc)
                
            # Now delete the user (Cascade should handle SupportTickets, CourseClasses, etc)
            db.session.delete(user)
            
        try:
            db.session.commit()
            print(f"Successfully purged {len(users_to_delete)} test users.")
        except Exception as e:
            db.session.rollback()
            print(f"Error occurred during purge: {e}")

if __name__ == "__main__":
    purge_test_users()
