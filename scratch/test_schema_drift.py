import sys
import os
import sqlite3

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Path to the temporary db
DB_PATH = 'scratch/drift_test.db'
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

def setup_drifted_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    # Create users table with only the backup columns
    cur.execute("""
    CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        username VARCHAR(100) NOT NULL,
        password_hash VARCHAR(200) NOT NULL,
        role VARCHAR(20),
        is_verified BOOLEAN,
        otp_code VARCHAR(6),
        otp_expiry TIMESTAMP,
        is_superadmin BOOLEAN DEFAULT 0,
        trial_ends_at TIMESTAMP,
        referral_code VARCHAR(50),
        referred_by VARCHAR(50),
        is_approved BOOLEAN DEFAULT 0,
        is_suspended BOOLEAN DEFAULT 0,
        account_status VARCHAR(20) DEFAULT 'active',
        upi_id VARCHAR(100),
        institute_name VARCHAR(150),
        teacher_id VARCHAR(20),
        ai_credits INTEGER DEFAULT 10,
        is_trial BOOLEAN DEFAULT 1,
        has_completed_onboarding BOOLEAN DEFAULT 0
    );
    """)
    
    # Create course_classes table with only the backup columns (no institute_id)
    cur.execute("""
    CREATE TABLE course_classes (
        id INTEGER PRIMARY KEY,
        grade_level INTEGER,
        subject VARCHAR(100),
        user_id INTEGER,
        monthly_fee INTEGER,
        class_code VARCHAR(10)
    );
    """)
    
    # Create batches table with only backup columns
    cur.execute("""
    CREATE TABLE batches (
        id INTEGER PRIMARY KEY,
        course_class_id INTEGER,
        name VARCHAR(100)
    );
    """)
    
    # Insert matharcade user
    cur.execute("""
    INSERT INTO users (id, username, password_hash, role, is_verified, is_approved, is_suspended, account_status)
    VALUES (4, 'matharcade2025@gmail.com', 'pbkdf2:sha256:1000000$9CHrt0b4xXLhP8RM$73767154144d88a96b98f93361fe946475e7470fee224956b0062e120661d8f5', 'teacher', 1, 1, 0, 'active');
    """)
    
    # Insert course class
    cur.execute("""
    INSERT INTO course_classes (id, grade_level, subject, user_id, monthly_fee, class_code)
    VALUES (3, 8, 'Math', 4, 0, 'DNTNGC');
    """)
    
    conn.commit()
    conn.close()

setup_drifted_db()

# Now run the Flask app and test querying User / dashboard
os.environ['DATABASE_URL'] = f'sqlite:///{os.path.abspath(DB_PATH)}'

from app import create_app  # noqa: E402
from app.models import User  # noqa: E402

app = create_app()

with app.app_context():
    print("Trying to query User table...")
    try:
        user = User.query.filter_by(username="matharcade2025@gmail.com").first()
        print("Successfully queried User:", user)
    except Exception:
        print("Querying User failed:")
        import traceback
        traceback.print_exc()

    print("Trying to access /teacher/dashboard...")
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = "4"
        
    try:
        resp = client.get("/teacher/dashboard")
        print(f"Status Code: {resp.status_code}")
        if resp.status_code == 500:
            print(resp.text[:1000])
    except Exception:
        import traceback
        traceback.print_exc()
