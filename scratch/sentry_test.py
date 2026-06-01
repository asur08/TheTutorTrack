import sentry_sdk
from flask import Flask

sentry_sdk.init(
    dsn="https://04addd4b0a32d2b473472e365e9bdcf9@o4511394093924352.ingest.us.sentry.io/4511394101723136",
    send_default_pii=True,
    traces_sample_rate=1.0,
)

app = Flask(__name__)

@app.route("/")
def hello_world():
    1/0  # intentionally raises ZeroDivisionError → captured by Sentry
    return "<p>Hello, World!</p>"

if __name__ == "__main__":
    app.run(port=5001, debug=False)
