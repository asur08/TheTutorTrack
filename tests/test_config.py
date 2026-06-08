import pytest
from app import create_app

def test_config_structure():
    """Verify that configuration parses correctly and critical keys exist."""
    app = create_app()
    
    # Assert core Flask configurations
    assert app.config['SECRET_KEY'] is not None
    assert app.config['SQLALCHEMY_DATABASE_URI'] is not None
    
    # Check max content length (should be configured for upload safety)
    assert 'MAX_CONTENT_LENGTH' in app.config
    assert app.config['MAX_CONTENT_LENGTH'] == 10 * 1024 * 1024
    
    # Verify rate limit configurations
    assert 'RATELIMIT_ENABLED' not in app.config or isinstance(app.config['RATELIMIT_ENABLED'], bool)

def test_required_env_vars_in_production(monkeypatch):
    """Verify that in production environments, the app fails to start if critical keys are missing."""
    # 1. Missing secret key
    monkeypatch.setenv('RENDER', 'true')
    monkeypatch.delenv('FLASK_SECRET_KEY', raising=False)
    monkeypatch.setenv('DATABASE_URL', 'postgresql://localhost/db')
    monkeypatch.delenv('IS_PULL_REQUEST', raising=False)
    
    with pytest.raises(RuntimeError) as excinfo:
        create_app()
    assert "FLASK_SECRET_KEY env var is required in production" in str(excinfo.value)

    # 2. Missing database URL
    monkeypatch.setenv('FLASK_SECRET_KEY', 'strong-secret-key')
    monkeypatch.delenv('DATABASE_URL', raising=False)
    with pytest.raises(RuntimeError) as excinfo:
        create_app()
    assert "DATABASE_URL env var is required in production" in str(excinfo.value)

    # 3. Pull Request preview env bypass
    monkeypatch.setenv('IS_PULL_REQUEST', 'true')
    app = create_app()
    assert app.config['SECRET_KEY'] == 'strong-secret-key'
