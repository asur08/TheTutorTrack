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
MAX_TOKEN_LENGTH = 2048  # Cloudflare's own limit


def verify_turnstile(
    token: str | None = None,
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

    failed = (False, "Security check failed. Please refresh and try again.")
    if not isinstance(token, str) or len(token) > MAX_TOKEN_LENGTH:
        return failed

    try:
        payload = {
            "secret": secret_key,
            "response": token,
        }
        resp = requests.post(TURNSTILE_VERIFY_URL, data=payload, timeout=5)
        if resp.status_code == 200:
            result = resp.json()
            if result.get("success"):
                return True, ""
            error_codes = result.get("error-codes", [])
            logger.warning(
                "Turnstile verification rejected: %s",
                error_codes,
            )
            return failed
        if resp.status_code >= 500:
            logger.warning("Turnstile upstream HTTP %s; failing open", resp.status_code)
            return True, ""
        logger.warning("Turnstile refused the request with HTTP %s", resp.status_code)
        return failed
    except (requests.ConnectionError, requests.Timeout) as exc:
        logger.warning("Turnstile verification connection error: %s; failing open", exc)
        return True, ""
    except Exception as exc:  # noqa: BLE001 - anything else can be caused by the visitor
        logger.warning("Turnstile verification failed: %s", type(exc).__name__)
        return failed
