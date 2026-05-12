"""
TutorTrack AI - WSGI Entry Point

This file serves as a light wrapper around the main 'app' package.
By importing 'app' from the 'app' package, we ensure that both 
'gunicorn app:app' and 'gunicorn wsgi:app' resolve to the same instance.
"""

import os
from dotenv import load_dotenv

# Load environment variables early
load_dotenv()

from app import app

if __name__ == '__main__':
    # O3/S18 FIX: When running wsgi.py directly, alias __main__ to 'wsgi'
    # to prevent double-importing and duplicate extension instances.
    import sys as _sys
    _sys.modules['wsgi'] = _sys.modules['__main__']
    
    port = int(os.environ.get('PORT', 5005))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    
    app.run(debug=debug, port=port)
