# System Stability & Regression Prevention Strategy

## 1. Overview & Core Philosophy
When a codebase reaches a state where fixing one bug breaks another feature, the system suffers from **high coupling** and **low test coverage**. To break this cycle, the development workflow must shift from reactive patching to proactive regression prevention.

This document outlines the engineering principles and implementation patterns required to ensure system stability in TutorTrack AI, allowing for confident deployments without collateral damage.

---

## 2. Structural Principles for Regression Prevention

```
[Tight Coupling: Fragile]
Your Code ───► Component A ───► Component B (Crashes entirely if B fails)

[Loose Coupling: Resilient]
Your Code ───► Component A ───► [ Try / Except Buffer ] ───► Component B (Graceful degradation)
```

### 2.1. Isolation of Side Effects (Decoupling)
* **Single Responsibility:** Each backend route, controller, and utility function must perform exactly one predictable task.
* **Context Isolation:** Global layout variables or context processors must never implicitly depend on unhandled state inside specific individual routes.
* **Defensive Coding:** Anticipate external failures (database downtime, missing attributes, missing columns). Wrap potentially volatile logic in isolation blocks to allow graceful degradation.

### 2.2. Immutable Database Migrations
* **Schema Version Control:** Never run manual SQL alterations (`ALTER TABLE`) directly on production environments.
* **Linear Execution:** Use migration tools (e.g., Alembic, Flask-Migrate) to generate chronological, immutable state files. Production databases must match the code's expected schema version identically before the application code initializes.
* **Runtime Schema Guards:** For development and production safety, use self-healing schema-guards (e.g., in `create_app()`) to automatically ensure missing tables/columns exist without disrupting boot.

---

## 3. Implementation Blueprints

### 3.1. Defensive Context Processors (Preventing Global Crashes)
When global components (like notification badges or navigation layouts) fail, they must not crash individual functional pages. In addition, database failures within context processors or blueprints must execute a rollback immediately to avoid secondary `InFailedSqlTransaction` errors across the application.

```python
# app/context_processors.py
import logging
from sqlalchemy.exc import SQLAlchemyError
from app.extensions import db

logger = logging.getLogger(__name__)

def inject_teacher_notifications():
    try:
        # Volatile database operations wrapped securely
        from app.models.course import Enrollment
        # ... fetch counts
        return {'pending_enrollments_count': count}
    except SQLAlchemyError as e:
        # Log the specific database error for developers to debug
        logger.error(f"Failed to load notifications gracefully: {str(e)}")
        
        # CRITICAL: Rollback the failed transaction block to keep the database session alive
        db.session.rollback()
        
        # Return a safe fallback value so the rest of the web page still renders perfectly
        return {
            'pending_enrollments_count': 0,
            'pending_fees_count': 0,
            'pending_posts_count': 0,
        }
```

### 3.2. Automated Integration & Regression Testing
Before pushing a bug fix, write a test that simulates the specific user journey to prevent that exact issue from ever returning to the production pipeline.

```python
# tests/test_routes.py
import pytest

def test_course_page_loads_successfully(client, authenticated_teacher, seed_batch_data):
    # Regression Test: Ensures that the course details page renders with a 200 OK
    # even when relationships (like batch.students) are lazily evaluated.
    
    # Simulate a user hitting the dynamic route
    response = client.get('/course/1')
    
    # Assertions act as an automated safety net
    assert response.status_code == 200
    assert b"TutorTrack" in response.data
    assert b"Student" in response.data
```

---

## 4. The Deployment Safety Pipeline

To deploy updates reliably without threatening live system uptime, enforce a strict multi-environment promotion pipeline:

1. **Local Development (Sandbox):**
   * Engineers write code, write migrations, and run manual updates.
   * Run the local automated test suite (`pytest`).

2. **Staging Environment (Simulated Production):**
   * A private mirror service hosted on Render/Hetzner, connected to an isolated staging database.
   * Automatically run database schema migrations (`flask db upgrade` / `build.sh`) and verify system flows.

3. **Production (Live Environment):**
   * Code is promoted *only* after passing all verification steps on Staging.

---

## 5. Daily Working Habits: The Boy Scout Rule

* **Write the Test First:** When a bug is identified, write an automated test that fails because of that bug.
* **Apply the Fix:** Write the minimal code necessary to make that specific test pass.
* **Wrap and Protect:** Add error handling buffers around the fixed section to guarantee future changes nearby cannot trigger a cascading failure.
