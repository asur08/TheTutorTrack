"""Institute settings management routes."""

import logging

from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Institute
from app.decorators import institute_admin_required
from app.security import INSTITUTE_SETTINGS_ALLOWED_FIELDS, enforce_allowlist
from . import bp

log = logging.getLogger(__name__)


@bp.route('/settings', methods=['GET', 'POST'])
@login_required
@institute_admin_required
@enforce_allowlist(INSTITUTE_SETTINGS_ALLOWED_FIELDS)
def settings():
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        address = request.form.get('address', '').strip()
        logo_url = request.form.get('logo_url', '').strip()
        upi_id = request.form.get('upi_id', '').strip()

        if not name:
            flash('Institute name is required.', 'error')
            return redirect(url_for('institute.settings'))

        try:
            institute.name = name
            institute.address = address or None
            institute.logo_url = logo_url or None
            institute.upi_id = upi_id or None
            db.session.commit()
            flash('Institute settings updated successfully.', 'success')
        except Exception:
            db.session.rollback()
            log.exception('Institute change failed')
            flash('Could not save. Please try again.', 'error')

        return redirect(url_for('institute.settings'))

    return render_template('institute/settings.html', institute=institute)
