from app import app, db
with app.test_client() as client:
    # try root
    resp = client.get('/')
    print("GET / :", resp.status_code)
    # try login
    resp = client.get('/login')
    print("GET /login :", resp.status_code)
