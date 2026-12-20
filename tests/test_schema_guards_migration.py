"""Boot-time schema guards now live in migration 0025 (audit point 19)."""
from sqlalchemy import inspect, text


def _app(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'guards.db'}")
    monkeypatch.setenv("FLASK_SKIP_SCHEMA_GUARD", "true")
    monkeypatch.delenv("APP_ENV", raising=False)
    from app import create_app
    return create_app()


def test_guards_skip_once_migrated_and_migration_repairs_columns(tmp_path, monkeypatch):
    from flask_migrate import upgrade
    from app.extensions import db
    from app import schema_guards

    app = _app(tmp_path, monkeypatch)
    with app.app_context():
        upgrade(revision="0024_fee_reconciliation_columns")
        assert schema_guards._guards_already_migrated(app) is False

        # A production database that missed a column the guards used to add.
        with db.engine.begin() as conn:
            conn.execute(text("ALTER TABLE users DROP COLUMN avatar_url"))
        assert "avatar_url" not in {c["name"] for c in inspect(db.engine).get_columns("users")}

        upgrade()  # runs 0025 and anything after it
        assert "avatar_url" in {c["name"] for c in inspect(db.engine).get_columns("users")}
        assert schema_guards._guards_already_migrated(app) is True


def test_boot_skips_guards_after_migration(tmp_path, monkeypatch):
    from flask_migrate import upgrade
    from app import schema_guards

    app = _app(tmp_path, monkeypatch)
    with app.app_context():
        upgrade()
    monkeypatch.delenv("FLASK_SKIP_SCHEMA_GUARD")
    called = []
    monkeypatch.setattr(schema_guards, "_column_guards", lambda a: called.append(1))
    monkeypatch.setattr(schema_guards, "_ensure_model_tables", lambda a: called.append(1))
    schema_guards.run_schema_guards(app)
    assert called == []
