import datetime
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///tutortrack.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='student')
    is_verified = db.Column(db.Boolean, default=True)
    is_approved = db.Column(db.Boolean, default=True)
    ai_credits = db.Column(db.Integer, default=10)

class CourseClass(db.Model):
    __tablename__ = 'course_classes'
    id = db.Column(db.Integer, primary_key=True)
    grade_level = db.Column(db.Integer, nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

class Batch(db.Model):
    __tablename__ = 'batches'
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course_classes.id'), nullable=False)
    name = db.Column(db.String(255), nullable=False)

def seed_dashboard_data():
    with app.app_context():
        db.create_all()

        teacher = User.query.filter_by(username='teacher_demo@example.com').first()
        if not teacher:
            print("Creating teacher_demo@example.com user...")
            teacher = User(
                username='teacher_demo@example.com', 
                password_hash=generate_password_hash('password123', method='pbkdf2:sha256'), 
                role='teacher',
                is_verified=True,
                is_approved=True,
                ai_credits=10
            )
            db.session.add(teacher)
            db.session.commit()
        else:
            teacher.is_verified = True
            teacher.is_approved = True
            teacher.ai_credits = 10
            db.session.commit()
        
        teacher_id = teacher.id

        # Create a course if not exists
        course = CourseClass.query.filter_by(user_id=teacher_id).first()
        if not course:
            print("Creating default course...")
            course = CourseClass(grade_level=12, subject='Mathematics', user_id=teacher_id)
            db.session.add(course)
            db.session.commit()

        print(f"Successfully seeded database. Teacher ID: {teacher_id}, Course ID: {course.id}")

if __name__ == '__main__':
    seed_dashboard_data()
