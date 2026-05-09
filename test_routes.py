import requests
import warnings
warnings.filterwarnings('ignore')

urls = [
    'http://127.0.0.1:5001/',
    'http://127.0.0.1:5001/login',
    'http://127.0.0.1:5001/signup',
    'http://127.0.0.1:5001/forgot-password'
]
for url in urls:
    r = requests.get(url)
    print(f"{url}: {r.status_code}")
