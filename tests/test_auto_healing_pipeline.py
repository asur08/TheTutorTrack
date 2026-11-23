"""
Unit tests for the TutorTrack AI Autonomous Self-Healing Pipeline.
Tests safety guardrails, circuit breakers, blast-radius blacklist, and schema validation.
"""
import pytest
from scripts.ci_auto_fixer import is_blacklisted as ci_is_blacklisted, AutoFixResponse, ModifiedFile
from scripts.sentry_auto_fixer import is_blacklisted as sentry_is_blacklisted, scan_files_from_trace, SentryFixResponse

def test_blast_radius_blacklist_blocks_sensitive_zones():
    """Verify that high-risk mission-critical files are blocked from automated modification."""
    # Migrations
    assert ci_is_blacklisted("migrations/versions/0024_add_fee_reconciliation_columns.py")
    assert sentry_is_blacklisted("migrations/versions/0001_initial.py")
    
    # Financial ledger
    assert ci_is_blacklisted("services/class_fee_service.py")
    assert sentry_is_blacklisted("services/class_fee_service.py")
    assert ci_is_blacklisted("blueprints/payment.py")
    assert sentry_is_blacklisted("blueprints/payment.py")
    
    # Core security & tenant isolation
    assert ci_is_blacklisted("app/schema_guards.py")
    assert sentry_is_blacklisted("app/schema_guards.py")
    assert ci_is_blacklisted("blueprints/auth.py")
    assert sentry_is_blacklisted("blueprints/auth.py")

def test_blast_radius_blacklist_allows_safe_zones():
    """Verify that regular application features and controllers are permitted for remediation."""
    assert not ci_is_blacklisted("blueprints/teacher/classes.py")
    assert not sentry_is_blacklisted("blueprints/teacher/classes.py")
    assert not ci_is_blacklisted("templates/landing.html")
    assert not sentry_is_blacklisted("blueprints/pages.py")
    assert not ci_is_blacklisted("utils/helpers.py")

def test_trace_scanner_extracts_codebase_files():
    """Verify that stacktraces and culprits correctly resolve to repository files."""
    dummy_trace = """
    Traceback (most recent call last):
      File "/Users/lakshmi/Documents/GitHub/TutorTrack AI/app/__init__.py", line 536, in index
        return render_template('landing.html', carousel_images=carousel_images)
      File "/Users/lakshmi/Documents/GitHub/TutorTrack AI/blueprints/pages.py", line 18, in settings
        return render_template('settings.html')
    """
    found = scan_files_from_trace(dummy_trace, culprit="blueprints/pages.py in settings")
    assert "blueprints/pages.py" in found
    assert "app/__init__.py" in found

def test_autofix_schema_parsing():
    """Verify AutoFixResponse schema parsing and validation."""
    data = {
        "explanation": "Fixed NoneType check when batch has no active students.",
        "regression_test": "def test_empty_batch(): pass",
        "regression_test_path": "tests/test_autofix_empty_batch.py",
        "files": [
            {
                "path": "blueprints/teacher/classes.py",
                "content": "# full content here"
            }
        ]
    }
    resp = AutoFixResponse(**data)
    assert resp.explanation == "Fixed NoneType check when batch has no active students."
    assert len(resp.files) == 1
    assert resp.files[0].path == "blueprints/teacher/classes.py"

def test_sentry_schema_parsing():
    """Verify SentryFixResponse schema parsing and validation."""
    data = {
        "explanation": "Safely guarded against missing metadata dictionary keys.",
        "regression_test": "def test_missing_key(): pass",
        "regression_test_path": "tests/test_sentry_PROJECT_10.py",
        "files": [
            {
                "path": "services/ai_service.py",
                "content": "# updated content"
            }
        ]
    }
    resp = SentryFixResponse(**data)
    assert resp.explanation == "Safely guarded against missing metadata dictionary keys."
    assert len(resp.files) == 1
