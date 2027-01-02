"""
Configuration loader for WhatsApp Bot Server.
Loads environment variables from .env file with sensible defaults.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Locate and load .env from the repo root
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Provider toggle: "meta" or "gupshup"
WHATSAPP_PROVIDER = os.getenv("WHATSAPP_PROVIDER", "meta").strip().lower()

# Meta WhatsApp Cloud API settings
META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "").strip()
META_APP_SECRET = os.getenv("META_APP_SECRET", "").strip()
META_APP_ID = os.getenv("META_APP_ID", "").strip()

PHONE_NUMBER_ID = (
    os.getenv("PHONE_NUMBER_ID")
    or os.getenv("META_PHONE_NUMBER_ID")
    or os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    or ""  # no built-in default: an old ID here sends from the wrong account
).strip()

WABA_ID = (
    os.getenv("WABA_ID")
    or os.getenv("META_WABA_ID")
    or ""
).strip()

VERIFY_TOKEN = (
    os.getenv("VERIFY_TOKEN")
    or os.getenv("META_VERIFY_TOKEN")
    or ""  # SEC-H6: no built-in default; set VERIFY_TOKEN on the server
).strip()

META_API_VERSION = os.getenv("META_API_VERSION", "v22.0").strip()
TEST_RECIPIENT_PHONE = os.getenv("TEST_RECIPIENT_PHONE", "917736471270").strip()

# Gupshup settings (for utilizing pre-paid wallet credits)
GUPSHUP_API_KEY = os.getenv("GUPSHUP_API_KEY", "").strip()
GUPSHUP_APP_NAME = os.getenv("GUPSHUP_APP_NAME", "").strip()
GUPSHUP_SOURCE_NUMBER = (
    os.getenv("GUPSHUP_SOURCE_NUMBER")
    or os.getenv("GUPSHUP_SRC_PHONE")
    or ""
).strip()
GUPSHUP_WEBHOOK_SECRET = os.getenv("GUPSHUP_WEBHOOK_SECRET", "").strip()

# Server port
SERVER_PORT = int(os.getenv("BOT_SERVER_PORT", "8000"))
SERVER_HOST = os.getenv("BOT_SERVER_HOST", "0.0.0.0")
