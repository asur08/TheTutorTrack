#!/usr/bin/env python3
"""
TutorTrack AI — Setup WhatsApp Conversational Components (Commands & Ice Breakers)
Configures slash commands and tappable ice breaker prompts via Meta WhatsApp Cloud API.

Usage:
  # View currently configured components:
  python scripts/setup_whatsapp_conversational_components.py --get

  # Register default TutorTrack AI components:
  python scripts/setup_whatsapp_conversational_components.py

  # With explicit credentials:
  python scripts/setup_whatsapp_conversational_components.py --phone-id <ID> --token <ACCESS_TOKEN>
"""
import argparse
import json
import os
import sys

# Add project root to sys.path so app imports work
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.whatsapp_service import (
    whatsapp_service,
    DEFAULT_WHATSAPP_COMMANDS,
    DEFAULT_WHATSAPP_ICE_BREAKERS,
)


def main():
    parser = argparse.ArgumentParser(description="Configure Meta WhatsApp Conversational Components")
    parser.add_argument("--get", action="store_true", help="View current conversational components configuration")
    parser.add_argument("--phone-id", type=str, default="", help="Meta WhatsApp Phone Number ID (or via WHATSAPP_PHONE_NUMBER_ID)")
    parser.add_argument("--token", type=str, default="", help="Meta WhatsApp Access Token (or via WHATSAPP_ACCESS_TOKEN)")
    args = parser.parse_args()

    phone_id = (
        args.phone_id
        or os.environ.get("META_PHONE_NUMBER_ID")
        or os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
        or ""
    ).strip()
    token = (
        args.token
        or os.environ.get("META_WHATSAPP_ACCESS_TOKEN")
        or os.environ.get("WHATSAPP_ACCESS_TOKEN")
        or os.environ.get("META_ACCESS_TOKEN")
        or ""
    ).strip()

    print("=" * 65)
    print("  TutorTrack AI — WhatsApp Conversational Components")
    print("=" * 65)

    if args.get:
        print(f"Fetching conversational automation for Phone Number ID: {phone_id or '(Not specified, showing spec)'}")
        res = whatsapp_service.get_conversational_automation(phone_number_id=phone_id, access_token=token)
        print(json.dumps(res, indent=2))
        return

    print("Registering Default TutorTrack AI Conversational Components:")
    print(f"  • {len(DEFAULT_WHATSAPP_ICE_BREAKERS)} Ice Breakers (prompts)")
    for i, p in enumerate(DEFAULT_WHATSAPP_ICE_BREAKERS, 1):
        print(f"     [{i}] {p}")
    print(f"  • {len(DEFAULT_WHATSAPP_COMMANDS)} Slash Commands")
    for c in DEFAULT_WHATSAPP_COMMANDS:
        print(f"     /{c['command_name']:<12} — {c['command_description']}")

    print("\nDispatching configuration to Meta Graph API...")
    res = whatsapp_service.configure_conversational_automation(
        phone_number_id=phone_id,
        access_token=token,
    )
    print("Response from Meta:")
    print(json.dumps(res, indent=2))

    if res.get("success") or res.get("mock"):
        print("\n✅ Successfully configured Conversational Components!")
        print("Note: To test in WhatsApp client, clear chat history with the business number and reopen the thread.")
    else:
        print(f"\n❌ Error configuring Conversational Components: {res.get('error')}")


if __name__ == "__main__":
    main()
