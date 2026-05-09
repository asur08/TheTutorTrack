from app import app, db, User
from flask_login import login_user

with app.app_context():
    user = User.query.filter_by(username='matharcade2025@gmail.com').first()
    if user:
        with app.test_client(user=user) as client:
            resp = client.get('/parent/dashboard', follow_redirects=True)
            print("GET /parent/dashboard :", resp.status_code)
            if resp.status_code == 500:
                print(resp.data.decode('utf-8'))
