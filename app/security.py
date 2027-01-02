"""Mass-assignment protection and strict field-allowlist guards.

Defends user creation, authentication, onboarding, profile update, and
institute endpoints against client-supplied privilege escalation fields
(e.g., ``is_admin=true``, ``is_superadmin=true``, ``role=admin``,
``ai_credits=99999``, ``plan_type=enterprise``).

Defense-in-depth layers:
1. Key normalization catches camelCase (``isAdmin``), dot notation
   (``user.is_admin``), bracket notation (``user[is_admin]``), and nested
   JSON objects.
2. Privileged fields and disallowed roles are rejected upfront with HTTP 403
   and recorded in ``AuditLog`` (``action="mass_assignment_blocked"``).
3. ``extract_allowed_fields`` / ``g.safe_payload`` strictly filter inputs to
   per-route allowlists (deny-by-default) before route logic runs.
4. Model-level ``safe_assign`` / ``User.safe_update`` enforces allowlists at
   the ORM boundary.
"""

from __future__ import annotations

import logging
import re
from functools import wraps
from typing import AbstractSet, Any, Iterable, Mapping

from flask import flash, g, jsonify, make_response, request
from flask_login import current_user

from app.extensions import db

log = logging.getLogger(__name__)


class MassAssignmentError(ValueError):
    """Raised when code attempts to assign a protected or non-allowlisted field."""


# ---------------------------------------------------------------------------
# Protected fields & canonical allowlists
# ---------------------------------------------------------------------------

PRIVILEGED_USER_FIELDS: frozenset[str] = frozenset({
    "id",
    "is_admin",
    "admin",
    "is_superadmin",
    "superadmin",
    "is_staff",
    "staff",
    "is_owner",
    "owner",
    "permissions",
    "permission",
    "privileges",
    "privilege",
    "is_approved",
    "approved",
    "is_verified",
    "verified",
    "is_suspended",
    "suspended",
    "account_status",
    "ai_credits",
    "plan_type",
    "paid_until",
    "is_trial",
    "trial_started_at",
    "trial_ends_at",
    "primary_institute_id",
    "institute_admin_of",
    "referral_credits_months",
    "referral_discount_cycles_remaining",
    "whatsapp_usage_count",
    "whatsapp_extra_credits",
    "whatsapp_reset_at",
    "credits_reset_at",
    "password_hash",
    "session_token",
    "otp_code",
    "otp_expiry",
    "phone_otp_hash",
    "phone_otp_expiry",
    "otp_attempts",
    "otp_cooldown_ends_at",
    "app_metadata",
    "app_metadata_json",
    "uuid",
    "linked_teacher_id",
    "linked_batch_id",
    "linked_at",
    "teacher_id",
    "student_code",
    "referral_code",
    "consent_granted",
    "consent_timestamp",
    "has_completed_onboarding",
    "has_completed_profile_onboarding",
    "created_at",
})

PRIVILEGED_ROLE_VALUES: frozenset[str] = frozenset({
    "admin",
    "superadmin",
    "super_admin",
    "administrator",
    "root",
    "owner",
    "staff",
    "moderator",
    "superuser",
})

ALLOWED_SIGNUP_ROLES: frozenset[str] = frozenset({"teacher", "student", "parent"})
ALLOWED_INSTITUTE_INVITE_ROLES: frozenset[str] = frozenset({"coordinator", "instructor"})

SIGNUP_ALLOWED_FIELDS: frozenset[str] = frozenset({
    "username",
    "email",
    "password",
    "confirm_password",
    "role",
    "display_name",
    "name",
    "upi_id",
    "referred_by",
    "ref",
    "parent_guardian_email",
    "age",
    "join_code",
    "invite_token",
    "is_institute",
    "plan",
    "csrf_token",
    "cf-turnstile-response",
    "submit",
})

OAUTH_START_ALLOWED_FIELDS: frozenset[str] = frozenset({
    "role",
    "join_code",
    "next",
    "plan",
})

PROFILE_UPDATE_ALLOWED_FIELDS: frozenset[str] = frozenset({
    "display_name",
    "institute_name",
    "email",
    "current_password",
    "upi_id",
    "phone_number",
    "referral_code",
    "csrf_token",
    "submit",
})

ONBOARDING_ALLOWED_FIELDS: frozenset[str] = frozenset({
    "display_name",
    "institute_name",
    "upi_id",
    "is_institute",
    "referral_code",
    "csrf_token",
    "submit",
})

STUDENT_ONBOARDING_ALLOWED_FIELDS: frozenset[str] = frozenset({
    "age",
    "parent_guardian_email",
    "csrf_token",
    "submit",
})

AUTH_RECONCILE_ALLOWED_FIELDS: frozenset[str] = frozenset({
    "email",
    "uuid",
})

INSTITUTE_SETTINGS_ALLOWED_FIELDS: frozenset[str] = frozenset({
    "name",
    "address",
    "logo_url",
    "upi_id",
    "csrf_token",
    "submit",
})

INSTITUTE_INVITE_ALLOWED_FIELDS: frozenset[str] = frozenset({
    "email",
    "role",
    "csrf_token",
    "submit",
})


# ---------------------------------------------------------------------------
# Normalization & detection
# ---------------------------------------------------------------------------

_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_BRACKET_PATH_RE = re.compile(r"\[([^\[\]]*)\]")

# Real forms stay far below these. Anything larger is refused before it is
# scanned, so one request can't use up a worker's time or memory.
MAX_KEY_LENGTH = 200
MAX_KEY_COUNT = 1000
MAX_KEY_DEPTH = 10
MAX_ROLE_LENGTH = 50


def _oversized_reason(payload: Mapping[str, Any]) -> str | None:
    """Why this payload is too large to scan, or None. Stops at the first limit."""
    count = 0
    level = [payload]
    for _depth in range(MAX_KEY_DEPTH):
        deeper = []
        for mapping in level:
            count += len(mapping)
            if count > MAX_KEY_COUNT:
                return "too many fields"
            for key, value in mapping.items():
                if len(str(key)) > MAX_KEY_LENGTH:
                    return "field name too long"
                if isinstance(value, Mapping):
                    deeper.append(value)
                elif isinstance(value, (list, tuple)) and len(value) > MAX_KEY_COUNT:
                    return "too many values"
        if not deeper:
            return None
        level = deeper
    return "too many nested fields"


def _to_snake_case(segment: str) -> str:
    s1 = _CAMEL_BOUNDARY_RE.sub(r"\1_\2", segment.strip())
    return s1.replace("-", "_").replace(" ", "_").lower()


def _extract_key_tokens(raw_key: str) -> list[str]:
    """Break keys like ``user[isAdmin]`` or ``user.is_admin`` into normalized tokens."""
    if not isinstance(raw_key, str):
        return []
    expanded = _BRACKET_PATH_RE.sub(r".\1", raw_key)
    parts = [p for p in expanded.split(".") if p.strip()]
    return [_to_snake_case(p) for p in parts]


def _iter_payload_items(
    payload: Mapping[str, Any],
    prefix: tuple[str, ...] = (),
) -> Iterable[tuple[str, list[str], Any]]:
    """Yield ``(original_key_path, normalized_tokens, value)`` recursively."""
    for raw_key, value in payload.items():
        tokens = list(prefix) + _extract_key_tokens(str(raw_key))
        key_path = ".".join(tokens) if tokens else str(raw_key)
        yield key_path, tokens, value
        if isinstance(value, Mapping):
            yield from _iter_payload_items(value, tuple(tokens))


def detect_privilege_escalation(
    payload: Mapping[str, Any] | None,
    *,
    allowed_fields: AbstractSet[str],
    allowed_roles: AbstractSet[str] | None = None,
) -> list[str]:
    """Return a sorted list of offending privileged/disallowed fields in ``payload``.

    Any key matching ``PRIVILEGED_USER_FIELDS`` (that is not explicitly in
    ``allowed_fields``) is flagged. If ``role`` is present:
    - When ``allowed_roles`` is ``None``, ``role`` itself is privileged and flagged.
    - When ``allowed_roles`` is provided, non-empty values outside
      ``allowed_roles`` (or inside ``PRIVILEGED_ROLE_VALUES``) are flagged.
    """
    if not payload:
        return []

    oversized = _oversized_reason(payload)
    if oversized:
        return [oversized]

    normalized_allowed = {_to_snake_case(f) for f in allowed_fields}
    normalized_roles = (
        {r.strip().lower() for r in allowed_roles}
        if allowed_roles is not None
        else None
    )

    offending: set[str] = set()

    for key_path, tokens, value in _iter_payload_items(payload):
        if not tokens:
            continue
        leaf = tokens[-1]

        # Check every token in nested/bracket paths for privileged attributes
        # (e.g. user[is_admin], app_metadata.role).
        for tok in tokens:
            if tok == "role":
                if normalized_roles is None or "role" not in normalized_allowed:
                    offending.add(key_path)
                elif isinstance(value, str) and len(value) > MAX_ROLE_LENGTH:
                    offending.add(key_path)
                elif isinstance(value, str):
                    role_val = value.strip().lower()
                    if role_val and (
                        role_val in PRIVILEGED_ROLE_VALUES
                        or role_val not in normalized_roles
                    ):
                        offending.add(f"{key_path}={role_val}")
                elif value is not None and not isinstance(value, Mapping):
                    offending.add(key_path)
            elif tok in PRIVILEGED_USER_FIELDS and tok not in normalized_allowed:
                offending.add(key_path)

        # Explicitly guard against role tampering when leaf is 'role'
        if leaf == "role" and isinstance(value, (list, tuple)):
            for item in value:
                item_str = str(item)[:MAX_ROLE_LENGTH + 1].strip().lower()
                if item_str and (
                    normalized_roles is None
                    or item_str in PRIVILEGED_ROLE_VALUES
                    or item_str not in normalized_roles
                ):
                    offending.add(f"{key_path}={item_str}")

    return sorted(offending)


def extract_allowed_fields(
    payload: Mapping[str, Any] | None,
    allowed_fields: AbstractSet[str],
) -> dict[str, Any]:
    """Return a shallow dict containing ONLY keys in ``allowed_fields``."""
    if not payload:
        return {}
    allowed_set = set(allowed_fields)
    return {k: payload[k] for k in payload if k in allowed_set}


def safe_assign(
    target: Any,
    data: Mapping[str, Any],
    allowed_fields: AbstractSet[str],
    *,
    strict: bool = True,
) -> list[str]:
    """Safely assign attributes from ``data`` onto ``target`` using an allowlist.

    Raises ``MassAssignmentError`` in ``strict=True`` mode if ``data`` contains
    any key outside ``allowed_fields`` or any protected field.
    Returns the list of updated field names.
    """
    if not data:
        return []

    allowed_set = set(allowed_fields)
    blocked = detect_privilege_escalation(data, allowed_fields=allowed_set)
    disallowed = sorted(k for k in data if k not in allowed_set)
    all_bad = sorted(set(blocked) | set(disallowed))

    if all_bad:
        if strict:
            raise MassAssignmentError(
                f"Mass assignment rejected for {type(target).__name__}: {all_bad}"
            )
        log.warning(
            "Ignored disallowed fields in safe_assign(%s): %s",
            type(target).__name__,
            all_bad,
        )

    updated: list[str] = []
    for key in sorted(data.keys()):
        if key in allowed_set and hasattr(target, key):
            setattr(target, key, data[key])
            updated.append(key)
    return updated


# ---------------------------------------------------------------------------
# Audit logging & Flask route decorator
# ---------------------------------------------------------------------------

def client_ip() -> str:
    """The visitor's address as our own web server saw it, never a header the
    visitor can type."""
    return (request.remote_addr or "127.0.0.1")[:45]


def log_mass_assignment_attempt(
    endpoint: str,
    blocked_fields: Iterable[str],
    user_id: int | None = None,
) -> None:
    """Record a blocked privilege-escalation / mass-assignment attempt in AuditLog."""
    # The names come from the request: keep what we store short.
    fields_list = [str(name)[:60] for name in sorted(set(blocked_fields))[:20]]
    log.warning(
        "SECURITY[mass_assignment_blocked]: endpoint=%s user_id=%s ip=%s fields=%s",
        endpoint,
        user_id,
        client_ip(),
        fields_list,
    )
    try:
        from app.models.user import AuditLog

        entry = AuditLog(
            user_id=user_id,
            action="mass_assignment_blocked",
            ip_address=client_ip(),
            user_agent=(request.headers.get("User-Agent") or "")[:500],
            status="blocked",
            details=f"Blocked fields on {endpoint}: {', '.join(fields_list)}"[:500],
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        log.warning("Failed to persist mass_assignment_blocked AuditLog: %s", exc)


def _wants_json_response() -> bool:
    return (
        request.is_json
        or request.path.startswith("/api/")
        or "application/json" in (request.headers.get("Accept") or "")
    )


def _reject_blocked_request(blocked_fields: list[str]):
    user_id = (
        current_user.id
        if getattr(current_user, "is_authenticated", False)
        else None
    )
    log_mass_assignment_attempt(request.path, blocked_fields, user_id=user_id)

    if _wants_json_response():
        return (
            jsonify({
                "success": False,
                "error": "Forbidden fields in request payload.",
                "blocked_fields": blocked_fields,
            }),
            403,
        )

    flash(
        "Security policy violation: restricted fields cannot be submitted.",
        "error",
    )
    return make_response(
        "Forbidden: restricted fields cannot be submitted.", 403
    )


def enforce_allowlist(
    allowed_fields: AbstractSet[str],
    *,
    allowed_roles: AbstractSet[str] | None = None,
    check_query_for_privileged: bool = True,
    strict_json_unknown: bool = False,
):
    """Decorator that rejects privileged/disallowed fields and populates ``g.safe_payload``.

    - Inspects query parameters (for privileged fields / disallowed roles),
      form data, and JSON payloads on mutating requests.
    - Immediately returns HTTP 403 and logs to ``AuditLog`` if any client tries
      to inject privileged fields (``is_admin``, ``is_superadmin``, ``role=admin``, etc.).
    - Stores strictly allowlisted input values in ``g.safe_payload`` (deny-by-default).
    """

    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            # 1. Check query parameters for privilege-escalation probing
            if check_query_for_privileged and request.args:
                query_dict = request.args.to_dict(flat=True)
                query_violations = detect_privilege_escalation(
                    query_dict,
                    allowed_fields=allowed_fields,
                    allowed_roles=allowed_roles,
                )
                if query_violations:
                    return _reject_blocked_request(query_violations)

            # 2. On mutating methods, validate body (JSON and/or form)
            body_payload: dict[str, Any] = {}
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                json_body = request.get_json(silent=True)
                if isinstance(json_body, Mapping):
                    body_payload.update(json_body)
                if request.form:
                    for k, v in request.form.items():
                        body_payload.setdefault(k, v)

                violations = detect_privilege_escalation(
                    body_payload,
                    allowed_fields=allowed_fields,
                    allowed_roles=allowed_roles,
                )
                if strict_json_unknown and isinstance(json_body, Mapping):
                    unknown = [
                        k for k in json_body.keys()
                        if k not in allowed_fields
                    ]
                    violations = sorted(set(violations) | set(unknown))

                if violations:
                    return _reject_blocked_request(violations)

            g.safe_payload = extract_allowed_fields(body_payload, allowed_fields)
            return f(*args, **kwargs)

        return decorated

    return decorator
