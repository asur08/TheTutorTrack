"""Reusable route decorators."""

import logging
from functools import wraps

from flask import Response, flash, make_response, redirect, url_for
from flask_login import current_user

from app.extensions import db

logger = logging.getLogger(__name__)


def require_ai_credits(cost=1):
    """Gate AI routes behind credit balance, consuming ``cost`` per call.

    Credits are only deducted when the route returns a successful response
    (HTTP 2xx). Failed requests do not consume credits.

    Supports both ``@require_ai_credits`` and ``@require_ai_credits(cost=3)``.
    """

    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if current_user.ai_credits is None or current_user.ai_credits <= 0:
                flash(
                    "You have used all your AI credits. Upgrade to continue.",
                    "error",
                )
                return redirect(url_for("pages.upgrade_prompt"))
            result = f(*args, **kwargs)
            # Only deduct credits on successful responses
            response = result if isinstance(result, Response) else make_response(result)
            if 200 <= response.status_code < 300:
                current_user.ai_credits = max(
                    0, (current_user.ai_credits or 0) - cost
                )
                db.session.commit()
            else:
                logger.warning(
                    "AI credit not deducted for user %s — response status %s",
                    current_user.id,
                    response.status_code,
                )
            return response

        return decorated

    # Allow bare @require_ai_credits (no parens)
    if callable(cost):
        f = cost
        cost = 1
        return decorator(f)

    return decorator


def admin_required(f):
    """Restrict route to superadmin users."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_superadmin:
            flash("You do not have permission to access this page.", "error")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)

    return decorated_function
