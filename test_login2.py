from app import app, db, User, generate_password_hash
import datetime

with app.app_context():
    u = User.query.filter_by(username="teacher_demo@example.com").first()
    if not u:
        u = User(username="teacher_demo@example.com", password_hash=generate_password_hash("password123"), role="teacher", is_verified=True, is_approved=True)
        db.session.add(u)
        db.session.commit()
        print("User created")
    else:
        print("User exists")
