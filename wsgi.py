"""
TutorTrack AI - Application Entry Point

This file serves as the facade for the application. It initializes the Flask app 
via the factory pattern and re-exports core extensions and models to maintain 
compatibility with existing blueprint lazy imports.
"""

import os
from dotenv import load_dotenv

# Load environment variables early
load_dotenv()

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
