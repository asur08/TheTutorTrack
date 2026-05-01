import datetime
from flask import Flask
from flask_sqlalchemy import SQLAlchemy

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

class DashboardBatch(db.Model):
    __tablename__ = 'dashboard_batches'
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    batch_name = db.Column(db.String(255), nullable=False)
    subject = db.Column(db.String(255), nullable=False)

class SyllabusTopic(db.Model):
    __tablename__ = 'syllabus_topics'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('dashboard_batches.id', ondelete='CASCADE'), nullable=False)
    topic_name = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(50), default='pending', nullable=False)
    planned_hours = db.Column(db.Float, default=0, nullable=False)
    taught_hours = db.Column(db.Float, default=0, nullable=False)

class TestScore(db.Model):
    __tablename__ = 'test_scores'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('dashboard_batches.id', ondelete='CASCADE'), nullable=False)
    student_name = db.Column(db.String(255), nullable=False)
    score = db.Column(db.Float, nullable=False)
    test_date = db.Column(db.Date, nullable=False)

def seed_dashboard_data():
    with app.app_context():
        db.create_all()

        teacher = User.query.filter_by(role='teacher').first()
        if not teacher:
            print("No teacher found. Creating a default teacher user 'teacher_demo'...")
            from werkzeug.security import generate_password_hash
            teacher = User(username='teacher_demo', password_hash=generate_password_hash('password123'), role='teacher')
            db.session.add(teacher)
            db.session.commit()
        
        teacher_id = teacher.id

        DashboardBatch.query.filter_by(teacher_id=teacher_id).delete()
        db.session.commit()

        batch1 = DashboardBatch(teacher_id=teacher_id, batch_name='Class 10-A', subject='Mathematics')
        batch2 = DashboardBatch(teacher_id=teacher_id, batch_name='Class 12-Science', subject='Physics')
        db.session.add_all([batch1, batch2])
        db.session.commit()

        topics = [
            SyllabusTopic(batch_id=batch1.id, topic_name='Algebraic Expressions', status='completed', planned_hours=10, taught_hours=10),
            SyllabusTopic(batch_id=batch1.id, topic_name='Quadratic Equations', status='completed', planned_hours=12, taught_hours=12),
            SyllabusTopic(batch_id=batch1.id, topic_name='Trigonometry', status='in_progress', planned_hours=15, taught_hours=8),
            SyllabusTopic(batch_id=batch1.id, topic_name='Geometry', status='pending', planned_hours=14, taught_hours=0),
            SyllabusTopic(batch_id=batch2.id, topic_name='Electrostatics', status='completed', planned_hours=20, taught_hours=20),
            SyllabusTopic(batch_id=batch2.id, topic_name='Magnetism', status='in_progress', planned_hours=18, taught_hours=10),
            SyllabusTopic(batch_id=batch2.id, topic_name='Optics', status='pending', planned_hours=22, taught_hours=0),
        ]
        db.session.add_all(topics)

        import calendar
        from random import randint, uniform

        students_10a = ['Alice Smith', 'Bob Johnson', 'Charlie Brown', 'Diana Prince', 'Evan Wright']
        students_12s = ['Fiona Gallagher', 'George Miller', 'Hannah Abbott', 'Ian Malcolm', 'Julia Roberts']

        current_date = datetime.date.today()
        scores = []

        for month_offset in range(5, -1, -1):
            test_date = current_date - datetime.timedelta(days=30 * month_offset)
            base_score_10a = 60 + (5 - month_offset) * 4
            base_score_12s = 65 + (5 - month_offset) * 3
            
            for student in students_10a:
                score_val = min(100, max(0, base_score_10a + randint(-10, 15)))
                scores.append(TestScore(batch_id=batch1.id, student_name=student, score=score_val, test_date=test_date))
                
            for student in students_12s:
                score_val = min(100, max(0, base_score_12s + randint(-10, 15)))
                scores.append(TestScore(batch_id=batch2.id, student_name=student, score=score_val, test_date=test_date))

        db.session.add_all(scores)
        db.session.commit()

        print(f"Successfully seeded database for teacher: {teacher.username}")

if __name__ == '__main__':
    seed_dashboard_data()
