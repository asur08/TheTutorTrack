# Graph Report - .  (2026-05-19)

## Corpus Check
- 162 files · ~185,838 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 774 nodes · 1394 edges · 17 communities detected
- Extraction: 77% EXTRACTED · 23% INFERRED · 0% AMBIGUOUS · INFERRED: 326 edges (avg confidence: 0.63)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_config.py, _validate_env()|config.py, _validate_env()]]
- [[_COMMUNITY_plan_limits.py, get_plan_config()|plan_limits.py, get_plan_config()]]
- [[_COMMUNITY_get_ai_credits_for_plan(), Return the monthly AI credit allocation for a given plan slug.|get_ai_credits_for_plan(), Return the monthly AI credit allocation for a given plan slug.]]
- [[_COMMUNITY_activate_plan(), Set the user's plan_type and replenish AI credits to the plan allocation.     Ca|activate_plan(), Set the user's plan_type and replenish AI credits to the plan allocation.     Ca]]
- [[_COMMUNITY_context_processors.py, _get_teacher_courses()|context_processors.py, _get_teacher_courses()]]
- [[_COMMUNITY_check_teacher_onboarding(), misc.py|check_teacher_onboarding(), misc.py]]
- [[_COMMUNITY_Flask context processors — injected into every template render.  Query results a, Return current teacher's courses, cached on ``g`` for the request.|Flask context processors — injected into every template render.  Query results a, Return current teacher's courses, cached on ``g`` for the request.]]
- [[_COMMUNITY_to_ist(), send_smart_email()|to_ist(), send_smart_email()]]
- [[_COMMUNITY_require_ai_credits(), Gate AI routes behind credit balance, consuming ``cost`` per call.      Credits|require_ai_credits(), Gate AI routes behind credit balance, consuming ``cost`` per call.      Credits]]
- [[_COMMUNITY_assessment.py, TestRecord|assessment.py, TestRecord]]
- [[_COMMUNITY_ParentInteraction, get_ai_service_config()|ParentInteraction, get_ai_service_config()]]
- [[_COMMUNITY_ai_service.py, GeminiPromptTooLarge|ai_service.py, GeminiPromptTooLarge]]
- [[_COMMUNITY_visual-regression.spec.ts, sentinel-crawler.spec.ts|visual-regression.spec.ts, sentinel-crawler.spec.ts]]
- [[_COMMUNITY_test_decorators.py, _make_user()|test_decorators.py, _make_user()]]
- [[_COMMUNITY_test_uploads.py, _make_user()|test_uploads.py, _make_user()]]
- [[_COMMUNITY_0000_initial_schema.py, _tables()|0000_initial_schema.py, _tables()]]
- [[_COMMUNITY_TutorTrackOrchestrator, .__init__()|TutorTrackOrchestrator, .__init__()]]

## God Nodes (most connected - your core abstractions)
1. `User` - 67 edges
2. `CourseClass` - 46 edges
3. `Services package — report generation, PDF rendering, etc.` - 38 edges
4. `teacher.py` - 38 edges
5. `StudentProfile` - 29 edges
6. `auth.py` - 29 edges
7. `teacher_content.py` - 29 edges
8. `os` - 29 edges
9. `test_uploads.py` - 23 edges
10. `__init__.py` - 22 edges

## Surprising Connections (you probably didn't know these)
- `app_plan_limits_py` --contains--> `plan_limits_get_ai_credits_for_plan`  [EXTRACTED]
   → 
- `app_plan_limits_py` --contains--> `plan_limits_activate_plan`  [EXTRACTED]
   → 
- `plan_limits_activate_plan` --calls--> `plan_limits_get_ai_credits_for_plan`  [EXTRACTED]
   → 
- `app_context_processors_py` --contains--> `context_processors_check_teacher_onboarding`  [EXTRACTED]
   → 
- `context_processors_rationale_1` --rationale_for--> `app_context_processors_py`  [EXTRACTED]
   → 
- `context_processors_rationale_21` --rationale_for--> `context_processors_get_teacher_courses`  [EXTRACTED]
   → 
- `context_processors_rationale_128` --rationale_for--> `context_processors_check_teacher_onboarding`  [EXTRACTED]
   → 
- `context_processors_rationale_168` --rationale_for--> `context_processors_register_context_processors`  [EXTRACTED]
   → 
- `app_utils_py` --contains--> `utils_to_ist`  [EXTRACTED]
   → 
- `app_helpers_py` --contains--> `helpers_send_smart_email`  [EXTRACTED]
   → 
- `app_helpers_py` --contains--> `helpers_send_report_email`  [EXTRACTED]
   → 
- `app_helpers_py` --contains--> `helpers_generate_family_code`  [EXTRACTED]
   → 
- `helpers_rationale_1` --rationale_for--> `app_helpers_py`  [EXTRACTED]
   → 
- `helpers_rationale_22` --rationale_for--> `helpers_is_safe_url`  [EXTRACTED]
   → 
- `helpers_rationale_35` --rationale_for--> `helpers_format_ist_date`  [EXTRACTED]
   → 
- `helpers_rationale_54` --rationale_for--> `helpers_send_smart_email`  [EXTRACTED]
   → 
- `helpers_rationale_72` --rationale_for--> `helpers_send_report_email`  [EXTRACTED]
   → 
- `helpers_rationale_89` --rationale_for--> `helpers_send_reset_email`  [EXTRACTED]
   → 
- `helpers_rationale_122` --rationale_for--> `helpers_generate_upi_link`  [EXTRACTED]
   → 
- `helpers_rationale_129` --rationale_for--> `helpers_generate_qr_url`  [EXTRACTED]
   → 

## Communities

### Community 4 - "config.py, _validate_env()"
Cohesion: 0.03
Nodes (21): _validate_env(), _resolve_limiter_storage_uri(), _is_production(), Config, Application configuration loaded from environment variables.  ``create_app()`` i, Crash loudly when required vars are missing in production., Default configuration — development-safe, production-strict., CurriculumMaster (+13 more)

### Community 1 - "plan_limits.py, get_plan_config()"
Cohesion: 0.03
Nodes (37): get_plan_config(), _count_teacher_courses(), _count_teacher_students(), can_create_course(), can_add_student(), Plan limits configuration and enforcement helpers.  Plan tiers:  'starter' | 'pr, Return the plan config dict for a user (or the current_user)., Total CourseClass rows owned by this teacher. (+29 more)

### Community 2 - "get_ai_credits_for_plan(), Return the monthly AI credit allocation for a given plan slug."
Cohesion: 0.04
Nodes (40): get_ai_credits_for_plan(), Return the monthly AI credit allocation for a given plan slug., Bare extension instances — no app binding.  Every extension is created here with, _generate_family_code(), parse_ist(), to_utc(), Generates a 6-digit alphanumeric code: 3 letters + 3 numbers., is_safe_url() (+32 more)

### Community 7 - "activate_plan(), Set the user's plan_type and replenish AI credits to the plan allocation.     Ca"
Cohesion: 0.06
Nodes (28): activate_plan(), Set the user's plan_type and replenish AI credits to the plan allocation.     Ca, GeminiPromptTooLarge, ValueError, _gemini_prompt_len(), gemini_generate(), _ensure_model_tables(), _ensure_file_hash_columns() (+20 more)

### Community 9 - "context_processors.py, _get_teacher_courses()"
Cohesion: 0.07
Nodes (24): _get_teacher_courses(), _is_teacher(), inject_teacher_courses(), inject_teacher_notifications(), register_context_processors(), admin_required(), Reusable route decorators., Restrict route to superadmin users. (+16 more)

### Community 6 - "check_teacher_onboarding(), misc.py"
Cohesion: 0.05
Nodes (23): check_teacher_onboarding(), MigrationLog, SupportTicket, MigrationLog, StudyResource, study_resource_assignments., TeacherCode, Plan, User, TeacherCode, and Plan models., CourseClass, Enrollment, Batch, ClassSchedule, DashboardBatch models., ClassSession and Attendance models. (+15 more)

### Community 0 - "Flask context processors — injected into every template render.  Query results a, Return current teacher's courses, cached on ``g`` for the request."
Cohesion: 0.07
Nodes (77): Flask context processors — injected into every template render.  Query results a, Return current teacher's courses, cached on ``g`` for the request., Auto-complete onboarding when teacher hits all three milestones., Attach all context processors to *app*., Utility functions shared across blueprints and services., Reject open-redirect targets., Return ISO-8601 string in IST, or ``None``., Send a professional email using a Jinja2 template. (+69 more)

### Community 11 - "to_ist(), send_smart_email()"
Cohesion: 0.09
Nodes (22): to_ist(), send_smart_email(), send_report_email(), schedule_upcoming(), remind_fee(), generate_dues(), api_remind_fee(), dispatch_monthly_reports() (+14 more)

### Community 12 - "require_ai_credits(), Gate AI routes behind credit balance, consuming ``cost`` per call.      Credits"
Cohesion: 0.08
Nodes (14): require_ai_credits(), Gate AI routes behind credit balance, consuming ``cost`` per call.      Credits, app_with_routes(), Register temporary test routes that exercise each decorator.      Routes are add, _make_user(), test_verify_get_renders_form(), test_verify_correct_otp_marks_verified(), test_verify_wrong_otp_flashes_error() (+6 more)

### Community 8 - "assessment.py, TestRecord"
Cohesion: 0.06
Nodes (30): TestRecord, TestScore, Exam, ExamSection, Quiz, QuizAttempt, Homework, HomeworkStatus (+22 more)

### Community 15 - "ParentInteraction, get_ai_service_config()"
Cohesion: 0.12
Nodes (11): ParentInteraction, get_ai_service_config(), Return ``(model_name, temperature)`` based on user tier., parent_dashboard(), parent_interact(), Parent blueprint: dashboard, student progress monitoring, AI insights., submit_ticket(), _build_assistant_prompt() (+3 more)

### Community 10 - "ai_service.py, GeminiPromptTooLarge"
Cohesion: 0.06
Nodes (15): GeminiPromptTooLarge, _guarded_generate_content(), _gemini_prompt_len(), gemini_generate(), Gemini AI client initialization, prompt guard, and helpers., Raised when a caller exceeds GEMINI_PROMPT_MAX_CHARS., Best-effort character count for a Gemini ``contents`` argument., Single chokepoint for Gemini calls.      Raises ``GeminiPromptTooLarge`` if the (+7 more)

### Community 13 - "visual-regression.spec.ts, sentinel-crawler.spec.ts"
Cohesion: 0.03
Nodes (3): getSharedState(), readSharedState(), updateSharedState()

### Community 14 - "test_decorators.py, _make_user()"
Cohesion: 0.13
Nodes (16): _make_user(), _login(), TestAdminRequired, TestRequireAiCredits, Tests for app.decorators — admin_required and require_ai_credits., Create and persist a User with the given attributes., Log *user* in by injecting the session cookie., Unauthenticated requests should redirect to the login page. (+8 more)

### Community 5 - "test_uploads.py, _make_user()"
Cohesion: 0.08
Nodes (41): _make_user(), _make_course(), _make_batch(), _make_enrollment(), _make_homework(), _make_study_resource(), _login(), _create_file() (+33 more)

### Community 3 - "0000_initial_schema.py, _tables()"
Cohesion: 0.03
Nodes (25): _tables(), upgrade(), downgrade(), initial_schema  Revision ID: 0000 Revises: Create Date: 2026-04-29 00:00:00.0000, add_missing_columns_to_students  Revision ID: 0002 Revises: 0001 Create Date: 20, _has_column(), upgrade(), downgrade() (+17 more)

### Community 16 - "TutorTrackOrchestrator, .__init__()"
Cohesion: 0.39
Nodes (2): TutorTrackOrchestrator, Trigger the DesignBot using the last URL from shared state.

## Knowledge Gaps
- **130 isolated node(s):** `Application configuration loaded from environment variables.  ``create_app()`` i`, `Crash loudly when required vars are missing in production.`, `Default configuration — development-safe, production-strict.`, `Plan limits configuration and enforcement helpers.  Plan tiers:  'starter' | 'pr`, `Return the plan config dict for a user (or the current_user).` (+125 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **Thin community `TutorTrackOrchestrator, .__init__()`** (8 nodes): `TutorTrackOrchestrator`, `.__init__()`, `.ensure_state_exists()`, `.clear_state()`, `.run_bot()`, `.trigger_design_audit()`, `.execute_command()`, `Trigger the DesignBot using the last URL from shared state.`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.