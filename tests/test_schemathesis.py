"""
Schemathesis property-based fuzz tests for /api/* and friends.

What this catches that hand-written tests don't:
  - Endpoints that 500 on edge inputs (unicode, huge ints, missing fields)
  - Schema drift: response no longer matches what openapi.yaml declares
  - Missing security defaults: an "auth-required" path returning 200 anonymously
  - Header / content-type drift

Run locally:
    pytest tests/test_schemathesis.py -q

CI runs the same module with `--hypothesis-deadline=2000 --hypothesis-seed=...`
for reproducibility (see .github/workflows/api-fuzz.yml).
"""
from __future__ import annotations

import os
import pytest

# Schemathesis is an optional dev dep — skip cleanly if not installed
# so the wider pytest suite doesn't break for contributors who haven't
# installed the API-fuzz extras.
schemathesis = pytest.importorskip('schemathesis')

OPENAPI_PATH = os.path.join(os.path.dirname(__file__), '..', 'openapi.yaml')

# Default to the local dev server; override for CI staging targets.
BASE_URL = os.environ.get('SCHEMATHESIS_BASE_URL', 'http://localhost:5001')


schema = schemathesis.openapi.from_path(OPENAPI_PATH)
schema.base_url = BASE_URL


@schema.parametrize()
def test_api_contract(case):
    """One property-based test per (method, path) combination.

    Schemathesis generates random valid AND adversarial payloads, then
    asserts the response matches the schema. We deliberately do NOT
    pass `auth_token=...` — endpoints that require auth must reject
    anonymous calls cleanly (302/401/403), never crash with 5xx.
    """
    response = case.call()
    case.validate_response(response)

    # Belt-and-braces: NEVER allow a 500 from a bad input.
    assert response.status_code < 500, (
        f"{case.method} {case.path} returned {response.status_code} "
        f"for body={case.body!r}"
    )
