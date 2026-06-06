import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app, db
from app.models import User

def run_debug():
    app = create_app()
    
    with app.app_context():
        # Let's find matharcade user
        user = User.query.filter_by(username="matharcade2025@gmail.com").first()
        if not user:
            print("User matharcade2025@gmail.com not found in the DB!")
            return
        
        print(f"Found user: {user.username} (ID: {user.id})")
        print(f"Role: {user.role}, Approved: {user.is_approved}, Suspended: {user.is_suspended}, Status: {user.account_status}")
        
        # Request dashboard via test client
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["_user_id"] = str(user.id)
            
        print("Sending GET to /teacher/dashboard...")
        try:
            resp = client.get("/teacher/dashboard")
            print(f"Status Code: {resp.status_code}")
            print("Response text length:", len(resp.text))
            if resp.status_code == 500:
                print("--- Error Page Output ---")
                print(resp.text[:2000])
        except Exception as e:
            import traceback
            print("Exception raised:")
            traceback.print_exc()

if __name__ == "__main__":
    run_debug()
