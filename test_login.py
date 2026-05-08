import requests

r = requests.post("http://localhost:5005/login", data={"username": "teacher_demo@example.com", "password": "password123"}, allow_redirects=False)
print("Status Code:", r.status_code)
print("Headers:", r.headers)

if r.status_code == 302:
    redirect_url = "http://localhost:5005" + r.headers['Location']
    print(f"Following redirect to {redirect_url}")
    r2 = requests.get(redirect_url)
    print("Redirect Status Code:", r2.status_code)
    if r2.status_code == 500:
        print(r2.text)
