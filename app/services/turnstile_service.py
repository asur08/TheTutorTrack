"""Cloudflare Turnstile bot verification service.

Provides non-blocking, resilient verification for public authentication forms.
"""

from __future__ import annotations

import logging
import os
import requests
from flask import current_app, request

logger = logging.getLogger(__name__)

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def verify_turnstile(
    token: str | None = None,
    remote_ip: str | None = None,
) -> tuple[bool, str]:
    """Verify a Cloudflare Turnstile token from a form or JSON submission.

    Returns:
        tuple[bool, str]: (is_valid, error_message). When is_valid is True,
        error_message is empty.

    Defensive behaviors:
    - Bypasses verification if Turnstile keys are not configured or in testing.
    - Fails open on upstream Cloudflare server errors (5xx) or network timeouts
      so real users are never locked out during third-party incidents.
    """
    secret_key = current_app.config.get("CF_TURNSTILE_SECRET_KEY") or os.environ.get(
        "CF_TURNSTILE_SECRET_KEY"
    )
    site_key = current_app.config.get("CF_TURNSTILE_SITE_KEY") or os.environ.get(
        "CF_TURNSTILE_SITE_KEY"
    )

    # In test environments or when Turnstile keys are not configured, bypass gracefully
    is_testing = bool(
        current_app.config.get("TESTING") or os.environ.get("APP_ENV") == "testing"
    )
    if is_testing or not secret_key or not site_key:
        return True, ""

    if not token:
        # Extract from standard Cloudflare form field or JSON payload
        token = request.form.get("cf-turnstile-response")
        if not token:
            body = request.get_json(silent=True)
            if isinstance(body, dict):
                token = body.get("cf_turnstile_response") or body.get(
                    "cf-turnstile-response"
                )

    if not token:
        return False, "Bot verification required. Please complete the verification check."

    if not remote_ip:
        remote_ip = request.headers.get("CF-Connecting-IP") or request.headers.get(
            "X-Forwarded-For", request.remote_addr
        )
        if remote_ip and "," in remote_ip:
            remote_ip = remote_ip.split(",")[0].strip()

    try:
        payload = {
            "secret": secret_key,
            "response": token,
        }
        if remote_ip:
            payload["remoteip"] = remote_ip

        resp = requests.post(TURNSTILE_VERIFY_URL, data=payload, timeout=5)
        if resp.status_code == 200:
            result = resp.json()
            if result.get("success"):
                return True, ""
            error_codes = result.get("error-codes", [])
            logger.warning(
                "Turnstile verification rejected for IP %s: %s",
                remote_ip,
                error_codes,
            )
            return (
                False,
                "Security check failed. Please refresh and try again.",
            )
        else:
            logger.warning("Turnstile upstream HTTP %s; failing open", resp.status_code)
            return True, ""
    except Exception as exc:
        logger.warning("Turnstile verification connection error: %s; failing open", exc)
        return True, ""
