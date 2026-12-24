import random
import pytz
from datetime import date, datetime
import string
from urllib.parse import urlparse, urljoin
from flask import request, render_template, current_app
from flask_mail import Message

def is_safe_url(target):
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ('http', 'https') and \
           ref_url.netloc == test_url.netloc

def send_smart_email(recipient_email, subject, template_name, **kwargs):
    from app.helpers import send_email_async
    try:
        html = render_template(f"emails/{template_name}.html", **kwargs)
        msg = Message(subject, recipients=[recipient_email], html=html)
        return send_email_async(msg)
    except Exception as e:
        current_app.logger.error(f"Failed to send email to {recipient_email}: {e}")
        return False

def generate_upi_link(upi_id, name, amount, note):
    import urllib.parse
    # upi://pay?pa=upiid@bank&pn=Name&am=100.00&tn=Note&cu=INR
    params = {
        'pa': upi_id,
        'pn': name,
        'am': f"{float(amount):.2f}",
        'tn': note,
        'cu': 'INR'
    }
    return f"upi://pay?{urllib.parse.urlencode(params)}"

def generate_qr_url(data):
    import urllib.parse
    return f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={urllib.parse.quote(data)}"

def get_ai_service_config(user):
    """Kept for old imports; the real one is app.helpers.get_ai_service_config."""
    from app.helpers import get_ai_service_config as _cfg
    return _cfg(user)

def _generate_family_code():
    """Generates a 6-digit alphanumeric code: 3 letters + 3 numbers."""
    letters = ''.join(random.choices(string.ascii_uppercase, k=3))
    numbers = ''.join(random.choices(string.digits, k=3))
    return f"{letters}{numbers}"

# --- Time Utilities ---
IST = pytz.timezone('Asia/Kolkata')

def parse_ist(dt_str):
    if not dt_str:
        return None
    try:
        # Try different common formats
        for fmt in ('%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
            try:
                dt = datetime.strptime(dt_str, fmt)
                return IST.localize(dt)
            except ValueError:
                continue
    except Exception:
        pass
    return None

def to_utc(dt):
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = IST.localize(dt)
    return dt.astimezone(pytz.UTC)

def to_ist(dt):
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = pytz.UTC.localize(dt)
    return dt.astimezone(IST)


def ist_now():
    """Current time in India. Use this, never the server clock, for "today"."""
    return datetime.now(pytz.UTC).astimezone(IST)


def ist_today():
    """Today's date in India (the server runs on UTC, 5h30m behind)."""
    return ist_now().date()


def current_fee_month():
    """The month label stored in FeeLedger.month_year, e.g. "December 2026"."""
    return ist_now().strftime("%B %Y")


def fee_month_key(label):
    """Sort key for a stored month label. Unreadable labels sort first."""
    for fmt in ("%B %Y", "%b %Y"):
        try:
            return datetime.strptime((label or "").strip(), fmt).date()
        except ValueError:
            continue
    return date.min


def whatsapp_chat_link(phone, text):
    """A wa.me link that opens the teacher's own WhatsApp with ``text`` typed in.

    It opens a chat, it does not send anything, so never report it as "sent".
    Returns None when the number is not usable.
    """
    import re
    import urllib.parse

    digits = re.sub(r"\D", "", phone or "").lstrip("0")
    if len(digits) == 10:
        digits = "91" + digits
    if not 11 <= len(digits) <= 15:
        return None
    return f"https://wa.me/{digits}?text={urllib.parse.quote(text)}"
