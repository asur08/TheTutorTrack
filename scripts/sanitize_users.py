import os
import sys
# Make sure we can import from parent directory
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app, db, User

def sanitize_test_users():
    print("Starting sanitization of test users...")
    with app.app_context():
        # Retrieve all users whose username starts with 'test_'
        test_users = User.query.filter(User.username.like('test_%')).all()
        purged_count = 0
        for u in test_users:
            # Preserve the primary teacher account
            if u.username in ('test_teacher@thetutortrack.com', 'test_teacher@tutortrack.ai'):
                continue
            
            print(f"Deleting test user: {u.username}")
            db.session.delete(u)
            purged_count += 1
        
        db.session.commit()
        print(f"Sanitization complete! Purged {purged_count} test users.")

if __name__ == '__main__':
    sanitize_test_users()
