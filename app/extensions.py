"""Bare extension instances — no app binding.

Every extension is created here without an ``app`` argument. The
``create_app()`` factory in ``app/__init__.py`` calls ``ext.init_app(app)``
after Flask configuration is complete. This avoids circular imports: models
import ``db`` from here, blueprints import models, and none of them need a
reference to the application instance at import time.
"""

from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_mail import Mail
from flask_login import LoginManager
from authlib.integrations.flask_client import OAuth

db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address)
mail = Mail()
login_manager = LoginManager()
oauth = OAuth()

# AI and External Clients (Initialized in create_app or at module level if safe)
gemini_client = None
supabase_client = None

