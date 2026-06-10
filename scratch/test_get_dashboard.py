import app

ctx = app.app.app_context()
ctx.push()

user = app.User.query.filter_by(username='teacher@test.com').first()
print("User found:", user)

# Temporarily mark onboarding complete
original_status = user.has_completed_profile_onboarding
user.has_completed_profile_onboarding = True
app.db.session.commit()

try:
    with app.app.test_client() as client:
        with client.session_transaction() as sess:
            sess['_user_id'] = str(user.id)
            sess['_fresh'] = True
        
        resp = client.get('/teacher/dashboard')
        print("Response status:", resp.status_code)
        if resp.status_code == 500:
            print("Error content:")
            print(resp.data.decode('utf-8')[:2000])
        else:
            print("Response data sample:")
            print(resp.data.decode('utf-8')[:500])
finally:
    # Restore status
    user.has_completed_profile_onboarding = original_status
    app.db.session.commit()
