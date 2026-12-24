"""Institute creation and onboarding routes."""

import logging

from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user

from app.extensions import db
from app.services import InstituteService
from . import bp

log = logging.getLogger(__name__)


@bp.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    """Allow an existing teacher to create a new institute and become its admin."""
    if current_user.role not in ('teacher', 'admin'):
        flash('Only teachers can create an institute.', 'error')
        return redirect(url_for('teacher.teacher_dashboard'))

    # Monetization guard: creating an institute requires a Coaching Center ('center') or Institution ('institute') plan
    if getattr(current_user, 'plan_type', 'starter') not in ('center', 'institute') and not getattr(current_user, 'is_superadmin', False):
        flash('Creating an institute requires an active Coaching Center or Institution subscription plan. Please select a plan to proceed.', 'info')
        return redirect(url_for('auth.app_pricing', plan='center'))

    if current_user.institute_admin_of:
        flash('You already administer an institute.', 'info')
        return redirect(url_for('institute.dashboard'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        address = request.form.get('address', '').strip()

        if not name:
            flash('Institute name is required.', 'error')
            return redirect(url_for('institute.create'))

        if len(name) > 150:
            flash('Institute name must be 150 characters or fewer.', 'error')
            return redirect(url_for('institute.create'))

        try:
            inst = InstituteService.create_institute(
                name=name,
                admin_user_id=current_user.id,
                address=address or None,
            )
            flash(f'Institute "{inst.name}" created! You are now the administrator.', 'success')
            return redirect(url_for('institute.dashboard'))
        except Exception:
            db.session.rollback()
            log.exception('Institute change failed')
            flash('Could not create the institute. Please try again.', 'error')
            return redirect(url_for('institute.create'))

    return render_template('institute/create.html')
