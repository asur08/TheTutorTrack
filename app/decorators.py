"""Reusable route decorators."""

from functools import wraps

from flask import flash, redirect, url_for
from flask_login import current_user

from app.extensions import db


def require_ai_credits(cost=1):
    """Gate AI routes behind credit balance, consuming ``cost`` per call.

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
            current_user.ai_credits = max(0, (current_user.ai_credits or 0) - cost)
            db.session.commit()
            return result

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
