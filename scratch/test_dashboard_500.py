import sys
import os
import sqlite3

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

DB_PATH = 'scratch/drift_test_500.db'
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

def setup_drifted_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    # Create users table with VARCHAR user_id in course_classes (which represents the drift)
    # Wait, the drift is course_classes.user_id is VARCHAR(36) in PostgreSQL.
    # In SQLite, we can create course_classes.user_id as VARCHAR(36).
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
    
    # Here is the drifted column: user_id is VARCHAR(36)
    cur.execute("""
    CREATE TABLE course_classes (
        id INTEGER PRIMARY KEY,
        grade_level INTEGER,
        subject VARCHAR(100),
        user_id VARCHAR(36),
        monthly_fee INTEGER,
        class_code VARCHAR(10)
    );
    """)
    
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
    
    # Insert course class with user_id as string '4' (Postgres matches) or int 4
    # Wait, in the production DB it has VARCHAR(36) which holds string representation of user_id.
    cur.execute("""
    INSERT INTO course_classes (id, grade_level, subject, user_id, monthly_fee, class_code)
    VALUES (3, 8, 'Math', '4', 0, 'DNTNGC');
    """)
    
    conn.commit()
    conn.close()

setup_drifted_db()

os.environ['DATABASE_URL'] = f'sqlite:///{os.path.abspath(DB_PATH)}'

from app import create_app, db  # noqa: E402
from app.models import User  # noqa: E402

app = create_app()

with app.app_context():
    # Make sure onboarding is complete
    user = User.query.get(4)
    user.has_completed_profile_onboarding = True
    db.session.commit()

    print("Requesting teacher dashboard...")
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = "4"
        sess["_fresh"] = True

    resp = client.get("/teacher/dashboard")
    print(f"Status Code: {resp.status_code}")
    if resp.status_code == 500:
        print("Error content:")
        print(resp.text[:2000])
