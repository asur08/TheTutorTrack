"""CI drift gate (C4/I8): migrations alone must produce the model schema.

Builds a throwaway SQLite database purely from Alembic migrations (runtime
schema guards disabled) and asserts zero drift against SQLAlchemy metadata.
If this fails, someone changed a model without writing a migration — write
one; do not extend app/schema_guards.py.
"""
from sqlalchemy import inspect


def test_migrations_match_models(tmp_path, monkeypatch):
    db_file = tmp_path / "drift_gate.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("FLASK_SKIP_SCHEMA_GUARD", "true")
    # APP_ENV=testing would db.create_all() inside create_app and mask
    # missing migrations — this test must build schema from Alembic only.
    monkeypatch.delenv("APP_ENV", raising=False)

    from app import create_app
    from app.extensions import db
    from flask_migrate import upgrade

    app = create_app()
    with app.app_context():
        upgrade()  # alembic: base -> head

        insp = inspect(db.engine)
        db_tables = set(insp.get_table_names()) - {"alembic_version"}
        model_tables = set(db.metadata.tables.keys())

        missing_tables = sorted(model_tables - db_tables)
        assert not missing_tables, (
            f"Model tables missing from migrations: {missing_tables}. "
            "Write an Alembic migration (do not add schema guards)."
        )

        missing_cols = {}
        for t in sorted(model_tables & db_tables):
            model_cols = {c.name for c in db.metadata.tables[t].columns}
            actual_cols = {c["name"] for c in insp.get_columns(t)}
            gap = sorted(model_cols - actual_cols)
            if gap:
                missing_cols[t] = gap
        assert not missing_cols, (
            f"Model columns missing from migrations: {missing_cols}. "
            "Write an Alembic migration (do not add schema guards)."
        )
