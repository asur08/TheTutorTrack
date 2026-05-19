import sys
import os

# Ensure the app context is loaded correctly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app, db, User

def patch_legacy_users():
    print("Starting patch for legacy users...")
    
    with app.app_context():
        # Find users with NULL or missing fields for is_verified, is_approved, is_suspended, account_status
        users = User.query.filter(
            db.or_(
                User.is_verified == None,  # noqa: E711
                User.is_approved == None,  # noqa: E711
                User.is_suspended == None,  # noqa: E711
                User.account_status == None,  # noqa: E711
                User.username == "matharcade2025@gmail.com"
            )
        ).all()
        
        count = 0
        for user in users:
            print(f"Patching user: {user.username} (ID: {user.id})")
            if user.is_verified is None:
                user.is_verified = True
            
            if user.is_approved is None:
                user.is_approved = True
                
            if user.is_suspended is None:
                user.is_suspended = False
                
            if user.account_status is None:
                user.account_status = 'active'
                
            if user.username == "matharcade2025@gmail.com":
                user.ai_credits = 50
                
            count += 1
            
        if count > 0:
            db.session.commit()
            print(f"Successfully patched {count} legacy users.")
        else:
            print("No legacy users required patching.")
            
if __name__ == "__main__":
    patch_legacy_users()
