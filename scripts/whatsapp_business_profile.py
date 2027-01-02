"""Set up how TheTutorTrack's WhatsApp chat looks to parents.

Run on the server, where .env holds the Meta settings:

    cd /var/www/html && set -a && . ./.env && set +a
    venv/bin/python scripts/whatsapp_business_profile.py profile
    venv/bin/python scripts/whatsapp_business_profile.py request-name "TheTutorTrack"
    venv/bin/python scripts/whatsapp_business_profile.py status
    # after Meta approves the name (status says APPROVED):
    venv/bin/python scripts/whatsapp_business_profile.py register --pin 123456

profile       uploads LogoWhatsapp.png as the chat picture and fills About,
              description, website and category (Education).
request-name  asks Meta to change the name parents see. Meta reviews it.
status        shows the current name and any pending name request.
register      re-registers the number, needed once a new name is approved
              (within 14 days). The PIN is the number's two-step PIN.

Reads META_ACCESS_TOKEN / PHONE_NUMBER_ID / META_APP_ID / META_API_VERSION
the same way the app does. Uses only the standard library.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO = os.path.join(ROOT, "LogoWhatsapp.png")

ABOUT = "Tracking Simplified: attendance, marks, fees and homework for your child."
DESCRIPTION = (
    "TheTutorTrack helps tuition teachers and institutes keep parents updated. "
    "Check your child's attendance, test scores, progress reports and fee dues, "
    "and message the teacher, all here on WhatsApp."
)
WEBSITE = "https://thetutortrack.com"


def _config():
    pid = (
        os.environ.get("PHONE_NUMBER_ID")
        or os.environ.get("META_PHONE_NUMBER_ID")
        or os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
        or ""
    ).strip()
    token = (
        os.environ.get("META_ACCESS_TOKEN")
        or os.environ.get("META_WHATSAPP_ACCESS_TOKEN")
        or os.environ.get("WHATSAPP_ACCESS_TOKEN")
        or ""
    ).strip()
    version = (os.environ.get("META_API_VERSION") or "v22.0").strip()
    if not pid or not token:
        sys.exit("PHONE_NUMBER_ID and META_ACCESS_TOKEN must be set (load .env first).")
    return pid, token, version


def _call(method, url, token, body=None, headers=None, auth="Bearer"):
    data = None
    hdrs = {"Authorization": f"{auth} {token}"}
    if isinstance(body, (bytes, bytearray)):
        data = bytes(body)
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        sys.exit(f"Meta said HTTP {e.code}: {detail}")


def upload_logo(token, version, app_id, path=LOGO):
    """Resumable Upload API: returns the handle Meta wants for the picture."""
    size = os.path.getsize(path)
    query = urllib.parse.urlencode({
        "file_name": os.path.basename(path),
        "file_length": size,
        "file_type": "image/png",
    })
    session = _call("POST", f"https://graph.facebook.com/{version}/{app_id}/uploads?{query}", token)
    with open(path, "rb") as fh:
        result = _call(
            "POST",
            f"https://graph.facebook.com/{version}/{session['id']}",
            token,
            body=fh.read(),
            headers={"file_offset": "0"},
            auth="OAuth",
        )
    return result["h"]


def set_profile(app_id):
    pid, token, version = _config()
    if not app_id:
        sys.exit("META_APP_ID is needed to upload the logo (the app ID in Meta for Developers).")
    handle = upload_logo(token, version, app_id)
    result = _call("POST", f"https://graph.facebook.com/{version}/{pid}/whatsapp_business_profile", token, {
        "messaging_product": "whatsapp",
        "about": ABOUT,
        "description": DESCRIPTION,
        "websites": [WEBSITE],
        "vertical": "EDU",
        "profile_picture_handle": handle,
    })
    print("Profile updated:", result)


def request_name(name):
    pid, token, version = _config()
    query = urllib.parse.urlencode({"new_display_name": name})
    print("Name request sent:", _call("POST", f"https://graph.facebook.com/{version}/{pid}?{query}", token))
    print("Meta reviews it. Check with: status")


def status():
    pid, token, version = _config()
    fields = "verified_name,new_display_name,new_name_status,name_status,quality_rating"
    print(json.dumps(_call("GET", f"https://graph.facebook.com/{version}/{pid}?fields={fields}", token), indent=2))


def register(pin):
    pid, token, version = _config()
    result = _call("POST", f"https://graph.facebook.com/{version}/{pid}/register", token, {
        "messaging_product": "whatsapp",
        "pin": pin,
    })
    print("Registered:", result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("profile")
    p.add_argument("--app-id", default=os.environ.get("META_APP_ID", "").strip())
    n = sub.add_parser("request-name")
    n.add_argument("name")
    sub.add_parser("status")
    r = sub.add_parser("register")
    r.add_argument("--pin", required=True)
    args = parser.parse_args(argv)

    if args.cmd == "profile":
        set_profile(args.app_id)
    elif args.cmd == "request-name":
        request_name(args.name)
    elif args.cmd == "status":
        status()
    elif args.cmd == "register":
        register(args.pin)


if __name__ == "__main__":
    main()
