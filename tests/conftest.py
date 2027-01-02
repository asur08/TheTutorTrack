"""
Shared pytest fixtures.

Hits the real Flask app with a SQLite in-memory database so we don't
touch the developer's local dev DB. Each test gets a fresh app + DB
via `app` fixture; `client` is the standard Flask test client.
"""
import os
import sys
import pytest

# Tests live in tests/ — the app module is at repo root.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Force a known-good local config BEFORE app.py imports.
os.environ.setdefault('FLASK_SECRET_KEY', 'test-secret-key-not-for-prod')
os.environ.setdefault('WTF_CSRF_ENABLED', '0')
# Use SQLite in-memory so tests are hermetic.
os.environ['DATABASE_URL'] = 'sqlite://'
os.environ['APP_ENV'] = 'testing'
os.environ.pop('FLASK_ENV', None)
os.environ.pop('RENDER', None)
os.environ.pop('SENTRY_DSN', None)


@pytest.fixture()
def app():
    """Yields the Flask app with CSRF disabled and a clean SQLite DB."""
    import app as application
    import tempfile
    import shutil

    temp_upload_dir = tempfile.mkdtemp()
    application.app.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SQLALCHEMY_DATABASE_URI='sqlite:///:memory:',
        SERVER_NAME=None,
        UPLOAD_FOLDER=temp_upload_dir,
    )
    with application.app.app_context():
        application.db.create_all()
        yield application.app
        application.db.session.remove()
        application.db.drop_all()
    try:
        shutil.rmtree(temp_upload_dir)
    except Exception:
        pass


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    import app as application
    return application.db


# Set default profile onboarding to True for all test-created users to bypass redirects
from sqlalchemy import event  # noqa: E402
from app.models.user import User  # noqa: E402

@event.listens_for(User, 'init')
def set_default_profile_onboarding(target, args, kwargs):
    kwargs.setdefault('has_completed_profile_onboarding', True)



@pytest.fixture()
def institutes_on(app):
    """Institutes are hidden for now; tests of those pages switch them on."""
    app.config['INSTITUTES_ENABLED'] = True
    yield
    app.config.pop('INSTITUTES_ENABLED', None)
