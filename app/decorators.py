"""Reusable route decorators."""

import logging
from functools import wraps

from flask import Response, flash, make_response, redirect, url_for, request, abort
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


def institute_admin_required(f):
    """Restrict route to institute administrators/coordinators."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            if request.path.startswith("/api/") or request.blueprint == "api":
                return {"error": "Unauthorized", "details": "Authentication required"}, 401
            flash("Please log in to access this page.", "error")
            return redirect(url_for("auth.login"))

        is_admin = False
        if current_user.institute_admin_of and current_user.institute_admin_of == current_user.primary_institute_id:
            is_admin = True
        else:
            from app.models import InstituteTeacher
            membership = InstituteTeacher.query.filter_by(
                institute_id=current_user.primary_institute_id,
                user_id=current_user.id,
                is_active=True
            ).first()
            if membership and membership.role == "coordinator":
                is_admin = True

        if not is_admin:
            if request.path.startswith("/api/") or request.blueprint == "api":
                return {"error": "Forbidden", "details": "Institute admin privileges required"}, 403
            flash("You do not have permission to access this page.", "error")
            return redirect(url_for("teacher.teacher_dashboard"))

        return f(*args, **kwargs)

    return decorated_function


def institute_scope_required(model_class, id_param="id"):
    """Verify that the requested resource is scoped to the user's primary institute or owned by them."""

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            resource_id = kwargs.get(id_param)
            if not resource_id:
                if request.path.startswith("/api/") or request.blueprint == "api":
                    return {"error": "Bad Request", "details": f"Missing {id_param} parameter"}, 400
                abort(400, description=f"Missing {id_param} parameter")

            if not current_user.is_authenticated:
                if request.path.startswith("/api/") or request.blueprint == "api":
                    return {"error": "Unauthorized", "details": "Authentication required"}, 401
                return redirect(url_for("auth.login"))

            from app.services import DataScopingService
            if not DataScopingService.has_resource_access(current_user, model_class, resource_id):
                if request.path.startswith("/api/") or request.blueprint == "api":
                    return {"error": "Forbidden", "details": "Resource access denied"}, 403
                flash("You do not have access to this resource.", "error")
                return redirect(url_for("teacher.teacher_dashboard"))

            return f(*args, **kwargs)

        return decorated_function

    return decorator
