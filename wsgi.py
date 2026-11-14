"""
TutorTrack AI - Application Entry Point

This file serves as the facade for the application. It initializes the Flask app 
via the factory pattern and re-exports core extensions and models to maintain 
compatibility with existing blueprint lazy imports.
"""

import os
import socket
from dotenv import load_dotenv

# Load environment variables early
load_dotenv()

# Allow HTTP transport for OAuth only in local development
if os.environ.get('APP_ENV') != 'production' and not os.environ.get('HETZNER') and not os.environ.get('RENDER'):
    os.environ.setdefault('AUTHLIB_INSECURE_TRANSPORT', '1')

# Bound EVERY outbound socket (SMTP, Supabase, Google OAuth, Gemini) process-wide.
# Root cause of the production 524s: these third-party clients (Flask-Mail/smtplib,
# Authlib, supabase) expose no timeout, so a stalled external service on Hetzner's
# restricted egress hangs the worker thread indefinitely. With only a handful of
# worker slots, a few hung requests exhaust the pool and the whole site 524s.
# 30s is well under gunicorn's timeout (45s) and Cloudflare's 100s ceiling, so a
# stalled call now surfaces as a real error instead of a silent timeout.
# SQLite is file-based (no socket) so this never touches the DB.
socket.setdefaulttimeout(int(os.environ.get('SOCKET_TIMEOUT', '30')))

# --- App Factory Initialization ---
from app import create_app  # noqa: E402

app = create_app()

if __name__ == '__main__':
    # O3/S18 FIX: When running wsgi.py directly, alias __main__ to 'wsgi'
    # to prevent double-importing and duplicate extension instances.
    import sys as _sys
    _sys.modules['wsgi'] = _sys.modules['__main__']
    
    port = int(os.environ.get('PORT', 5005))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    
    app.run(debug=debug, port=port)
