# TutorTrack AI — Knowledge Graph Report

**Scope:** Backend (app.py, app/, templates/, tests/)
**Nodes:** 536 | **Edges:** 852 | **Communities:** 75

## Edge Confidence
- EXTRACTED: 631
- INFERRED: 107
- 1.0: 103
- 0.9: 8
- 0.8: 3

## Hub Nodes (Top 15 by degree)
| Node | Degree | Type | Community |
|------|--------|------|-----------|
| app.py | 223 | code | C0: app.py |
| All models re-exported for convenient imports.  Us | 35 | rationale | C1: All models re-exported fo |
| helpers.py | 22 | code | C2: helpers.py |
| User | 20 | code | C2: helpers.py |
| CourseClass | 19 | code | C2: helpers.py |
| StudentProfile | 17 | code | C2: helpers.py |
| user.py | 16 | code | C1: All models re-exported fo |
| assessment.py | 13 | code | C1: All models re-exported fo |
| Class Management Ledger | 13 | ? | C3: Class Management Ledger |
| app_extensions | 12 | ? | C?: ? |
| student.py | 12 | code | C1: All models re-exported fo |
| test_auth_routes.py | 12 | code | C9: test_auth_routes.py |
| Teacher Dashboard | 12 | ? | C3: Class Management Ledger |
| datetime | 11 | ? | C?: ? |
| test | 11 | ? | C?: ? |

## Communities
### C0: app.py (103 nodes)
Key: app.py · is_safe_url() · _resolve_limiter_storage_uri()
Types: {'code': 102, 'rationale': 1}

### C2: helpers.py (52 nodes)
Key: helpers.py · User · CourseClass
Types: {'code': 37, 'rationale': 15}

### C1: All models re-exported for convenient imports.  Usage:     from app.models impor (52 nodes)
Key: All models re-exported for convenient im · user.py · assessment.py
Types: {'code': 44, 'rationale': 8}

### C3: Class Management Ledger (41 nodes)
Key: Class Management Ledger · Teacher Dashboard · Teacher Fee Ledger Verification
Types: {'?': 41}

### C4: ai_service.py (24 nodes)
Key: ai_service.py · GeminiPromptTooLarge · GeminiPromptTooLarge
Types: {'code': 15, 'rationale': 9}

### C5: send_smart_email() (22 nodes)
Key: send_smart_email() · StudentProfile · HomeworkStatus
Types: {'code': 19, 'rationale': 3}

### C6: User Model (20 nodes)
Key: User Model · CourseClass Model · Student Model
Types: {'code': 19, 'document': 1}

### C7: admin_dashboard.html (19 nodes)
Key: admin_dashboard.html · Teacher List · Student List
Types: {'?': 19}

### C8: User (17 nodes)
Key: User · Batch · api_create_batch()
Types: {'code': 16, 'rationale': 1}

### C9: test_auth_routes.py (12 nodes)
Key: test_auth_routes.py · test_pricing_public() · test_forgot_password_public()
Types: {'code': 11, 'rationale': 1}

### C10: TutorTrackOrchestrator (9 nodes)
Key: TutorTrackOrchestrator · orchestrator.py · .run_bot()
Types: {'code': 8, 'rationale': 1}

### C12: Auth Page Shell (base_auth.html) (9 nodes)
Key: Auth Page Shell (base_auth.html) · send_reset_email() · Forgot Password / Token Reset Flow
Types: {'code': 3, 'document': 6}

### C11: config.py (9 nodes)
Key: config.py · _validate_env() · Config
Types: {'code': 6, 'rationale': 3}

### C13: file_service.py (8 nodes)
Key: file_service.py · compute_file_hash() · upload_file()
Types: {'code': 4, 'rationale': 4}

### C14: decorators.py (6 nodes)
Key: decorators.py · require_ai_credits() · admin_required()
Types: {'code': 3, 'rationale': 3}

### C15: conftest.py (6 nodes)
Key: conftest.py · app() · client()
Types: {'code': 4, 'rationale': 2}

### C16: Graduation Cap Icon (6 nodes)
Key: Graduation Cap Icon · Icon 192x192 · Connected Network Nodes
Types: {'?': 6}

### C17: generate_upi_link() (5 nodes)
Key: generate_upi_link() · generate_qr_url() · pay_fee()
Types: {'code': 3, 'rationale': 2}

### C18: test_payment_routes.py (5 nodes)
Key: test_payment_routes.py · test_payment_routes_require_auth() · test_buy_extension_requires_auth()
Types: {'code': 4, 'rationale': 1}

### C19: Performance Trend Chart (5 nodes)
Key: Performance Trend Chart · Jane Doe · Student Performance Reporting
Types: {'?': 5}

### C20: ? (5 nodes)

### C22: ? (4 nodes)

### C21: ? (4 nodes)

### C23: ? (4 nodes)

### C24: ? (4 nodes)

### C25: ? (4 nodes)

### C26: ? (3 nodes)

### C27: ? (3 nodes)

### C28: ? (2 nodes)

### C40: ? (2 nodes)

### C38: ? (2 nodes)

### C44: ? (2 nodes)

### C42: ? (2 nodes)

### C49: ? (2 nodes)

### C46: ? (2 nodes)

### C32: ? (2 nodes)

### C45: ? (2 nodes)

### C31: ? (2 nodes)

### C43: ? (2 nodes)

### C29: ? (2 nodes)

### C33: ? (2 nodes)

### C47: ? (2 nodes)

### C34: ? (2 nodes)

### C37: ? (2 nodes)

### C39: ? (2 nodes)

### C35: ? (2 nodes)

### C48: ? (2 nodes)

### C36: ? (2 nodes)

### C30: ? (2 nodes)

### C41: ? (2 nodes)

### C50: ? (2 nodes)

### C51: ? (2 nodes)

### C52: ? (2 nodes)

### C53: ? (2 nodes)

### C54: ? (2 nodes)

### C55: ? (2 nodes)

### C56: ? (1 nodes)

### C57: ? (1 nodes)

### C58: ? (1 nodes)

### C59: ? (1 nodes)

### C60: ? (1 nodes)

### C61: ? (1 nodes)

### C62: ? (1 nodes)

### C63: ? (1 nodes)

### C64: ? (1 nodes)

### C65: ? (1 nodes)

### C66: ? (1 nodes)

### C67: ? (1 nodes)

### C68: ? (1 nodes)

### C69: ? (1 nodes)

### C70: ? (1 nodes)

### C71: ? (1 nodes)

### C72: ? (1 nodes)

### C73: ? (1 nodes)

### C74: ? (1 nodes)

## Modularization Insights

Community mapping to proposed blueprints:
- **C0 (app.py, 103 nodes)** → Monolith hub. Routes + helpers. Target for decomposition.
- **C1 (models, 52 nodes)** → Already extracted to app/models/. ✓
- **C2 (helpers, 52 nodes)** → Already extracted to app/helpers.py. ✓
- **C3 (teacher dashboard, 41 nodes)** → Blueprint: teacher.py
- **C4 (AI service, 24 nodes)** → Already in app/services/ai_service.py. ✓
- **C5 (notifications, 22 nodes)** → Blueprint: notifications / student routes
- **C6 (model schemas, 20 nodes)** → Semantic overlay on C1 models
- **C7 (admin dashboard, 19 nodes)** → Blueprint: admin.py
- **C8 (API/batch, 17 nodes)** → Blueprint: api.py
- **C9 (auth tests, 12 nodes)** → Test module, stable
- **C10 (orchestrator, 9 nodes)** → Standalone bot service
- **C11 (config, 9 nodes)** → Already extracted. ✓
- **C12 (auth, 9 nodes)** → Blueprint: auth.py
- **C13 (file service, 8 nodes)** → Already in app/services/. ✓
- **C14 (decorators, 6 nodes)** → Already extracted. ✓

### Blueprint Extraction Order (by community coupling)
1. auth.py (C12) — least coupled, clean boundary
2. admin.py (C7) — self-contained dashboard
3. api.py (C8) — JSON endpoints, clear interface
4. teacher.py (C3) — biggest chunk, most routes
5. student.py (C5+C19) — student views + performance
6. parent.py (subset of C3) — parent dashboard
7. ai.py (C4 routes) — AI endpoint wrappers