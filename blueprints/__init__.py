"""
Flask blueprint package.

This package will eventually hold the full route layer split out of `app.py`:
  - auth.py     auth, billing, password reset, oauth reconcile
  - teacher.py  classes, batches, students, attendance, exams (TODO)
  - student.py  student portal, homework, fee payment (TODO)
  - admin.py    admin dashboard, approvals, support (TODO)
  - api.py      JSON endpoints (TODO)

The migration is incremental. Each route extracted from `app.py` lives here.
Routes still in `app.py` continue to work unchanged. To add another blueprint:

    1. Add a new module (e.g. teacher.py) with `bp = Blueprint('teacher', __name__)`.
    2. Move the routes; replace `@app.route` with `@bp.route`.
    3. In each route function, import deps lazily:  `from app import db, calculate_teacher_bill`.
       (Lazy imports avoid circular-import issues at module load.)
    4. In `app.py`, after all helpers are defined, register the blueprint:
           from blueprints.teacher import bp as teacher_bp
           app.register_blueprint(teacher_bp)
    5. Update every `url_for('auth.billing')` -> `url_for('auth.billing')` in templates and code.
"""
