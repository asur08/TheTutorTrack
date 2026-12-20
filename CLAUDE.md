# TutorTrack AI Guide & Context

## Development Commands

* **Start Flask Dev Server**: `python app.py` or `python wsgi.py` (ensure virtualenv is active: `source venv/bin/activate`)
* **Build Tailwind CSS**: `npm run build:css`
* **Watch Tailwind CSS**: `npm run watch:css`
* **Run Python Tests**: `pytest`
* **Run Playwright E2E Tests**: `npx playwright test`
* **Run visual Playwright E2E Tests**: `npm run test:visual`

---

## Coding Standards & Rules (from tutortrack_constitution.md)

### 1. Primary Directive
* **Stability over Speed**: Do not introduce new libraries, frameworks, or design patterns without explicit permission. Do not guess database schemas.

### 2. Execution Workflow
* **ACT 1 (Analyze)**: Read existing files and map dependencies.
* **ACT 2 (Architect)**: Write out a brief plan of action, identifying potential conflicts.
* **ACT 3 (Execute)**: Write clean, defensive code conforming to syntax rules.

### 3. Backend (Flask)
* **Error Handling**: NEVER allow 500 Internal Server Errors to surface as HTML pages. Wrap execution block-by-block or globally and return JSON: `{"error": "Message", "details": str(e)}` with appropriate HTTP status codes.
* **Timezones**: Database timestamps MUST be UTC (`datetime.utcnow()`). API responses and displays MUST convert to Indian Standard Time (IST) using the `format_ist_date()` helper.
* **Supabase Client**: Initialize once per route context and pass the user's Auth token in headers to ensure Row Level Security (RLS) policies trigger correctly.

### 4. Database (Supabase / Postgres)
* **Naming Conventions**: `snake_case` for all tables and columns.
* **Security**: Respect Row Level Security (RLS). Do not bypass RLS unless absolutely necessary for administrative/backend-only scripts.

---

## Active Implementation Plan: Institute Multi-Tenancy

### The Problem
TutorTrack today = **one teacher = one silo**. No way for an institute like Angle Tuition Center to onboard multiple teachers under one roof with centralized billing and admin oversight.
`User.institute_name` exists but is cosmetic — no relational data, no scoping, no shared quotas.

---

### Phase 1: Foundation — Schema (2-3 days)

**New tables:**

| Table | Purpose |
|-------|---------|
| **Institute** | name, address, logo_url, subscription_plan, razorpay_subscription_id, admin_user_id, is_active |
| **InstituteTeacher** | institute_id, user_id, role (coordinator/instructor), joined_at, is_active |
| **InstituteInvitation** | institute_id, email, token, expires_at, created_by |

**Modify existing tables** — add nullable `institute_id` FK to:
- CourseClass, Batch, StudentProfile, FeeLedger, Attendance, Exam, Score, Homework

**Extend User** — add `primary_institute_id` + `institute_admin_of` FKs (both nullable for backwards compat)

3 migrations: `0015_add_institutes`, `0016_add_institute_fks`, `0017_extend_user_model`

---

### Phase 2: Service Layer + Auth (2-3 days)

**New services:**
- **InstituteService** — CRUD, invite_teacher(), accept_invitation(), remove_teacher()
- **DataScopingService** — single source of truth for institute-scoped queries
- **QuotaService** — institute-level quota checks (replaces per-user checks for center/enterprise plans)
- **SubscriptionService** — Razorpay subscription at institute level

**New decorators:**
- `@institute_admin_required` — gates admin-only routes
- `@institute_scope_required` — verifies user belongs to same institute as resource

**Dual-role support:** Admin who teaches gets `role="teacher"` + `institute_admin_of=institute.id`. Auth checks both columns.

---

### Phase 3: Institute Blueprint (2-3 days)

New `blueprints/institute/` package:

| Route | Purpose |
|-------|---------|
| `/institute/dashboard` | KPIs: teacher count, student count, attendance %, fee collection |
| `/institute/teachers` | List, invite, remove teachers |
| `/institute/invite` | Send email invitations with token |
| `/institute/join/<token>` | Teacher accepts invitation |
| `/institute/settings` | Name, logo, address |
| `/institute/billing` | Plan, payment method, Razorpay subscription |
| `/institute/analytics` | Aggregated stats across all teachers |

---

### Phase 4: Scope Existing Routes (4-5 days) — **Highest Risk**

Modify every teacher blueprint query from:
```python
# Before
CourseClass.query.filter_by(user_id=current_user.id)

# After  
CourseClass.query.filter(
    db.or_(
        CourseClass.institute_id == current_user.primary_institute_id,
        db.and_(CourseClass.institute_id.is_(None), CourseClass.user_id == current_user.id)
    )
)
```

This OR logic preserves backwards compat — solo teachers (no institute) still work via user_id scoping.

Also extend: auth signup (institute creation flow), payment blueprint (institute billing).

---

### Phase 5: Testing (2-3 days)

| Test Type | Focus |
|-----------|-------|
| Unit | InstituteService, DataScopingService, QuotaService |
| Integration | Signup flow, invite/accept, billing webhook |
| **Backwards compat** | Solo teachers still work — **CRITICAL** |
| Security | Cross-institute access returns 403 |
| Performance | Dashboard with 500+ students < 2s |

---

### Phase 6: Data Migration (1-2 days, production)

Two scripts:
1. **migrate_existing_users.py** — create implicit Institute per solo teacher, set `primary_institute_id`
2. **backfill_institute_ids.py** — set `institute_id` on all existing CourseClass/Batch/Student rows

Must run in staging first, verify, then production during low-traffic window.

---

### Key Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| **Cross-institute data leak** | CRITICAL | DataScopingService as single source of truth + 403 tests on every route |
| **Backwards compat break** | CRITICAL | All new FKs nullable, OR-logic in queries, dedicated test suite |
| **Razorpay subscription failures** | HIGH | Idempotent creation, signature verification, daily reconciliation |
| **Role confusion (admin+teacher)** | MEDIUM | Separate columns, explicit badge in UI |

---

### Pricing Model for Institutes

Current tiers already hint at this:

| Tier | Target | Monthly |
|------|--------|---------|
| Starter | Solo tutor | Free/Low |
| Pro | Serious tutor | Mid |
| **Center** | **Small institute (1-8 teachers)** | Higher |
| **Enterprise** | **Large institute (unlimited)** | Custom |

Center and Enterprise become institute-level plans. Solo teachers stay on Starter/Pro with user-level billing.

---

### Angle Tuition Center Specifics

* **Structure**: 1 admin (owner/coordinator), 3-10 teachers (each running separate classes), 100-300 students (can belong to multiple classes/teachers).
* **Core Requirements**:
  * Centralized fee tracking dashboard for the administrator.
  * Shared parent portal across all children classes.
  * Consolidated timetable view of all teacher schedules.

<!-- BEGIN AWS Agent Toolkit rules -->
# AWS Guidance for the new AWS experience

This user has signed up for the new AWS experience. This experience lets you sign into AWS using a social provider and requires the following additional context.

Where this guidance conflicts with the project's own instructions, the project's instructions take precedence.

## Context

### Terminology:

- Say "project" instead of "account" — a project contains an AWS account and settings for sharing with other collaborators
- Say "team member" instead of "IAM user" — users are invited by email, not created or federated in IAM
- Say "AWS Settings" when referring to management tasks at [settings.aws.com](https://settings.aws.com/) (project management, billing, team members, spend limits). Users view their actual AWS resources in the AWS Management Console.
- Say "selected Region" when referring to the user's Region — not "home Region"
- The user has a managed IAM experience. This includes a managed service control policies (SCP) and resource control policies (RCP) that govern the use of AWS. They will still need to use IAM to create policies to let services work with each other. If there are questions about the SCPs or RCPs, go to the documentation at https://docs.aws.amazon.com/accounts/latest/reference/scps-and-rcps-for-projects.html

### Constraints:

- All projects share a single AWS Region determined by the user's contact address. Resources cannot be created in other Regions
- When developing:
  - MUST create all Regional resources in the project's assigned Region
  - You CAN create AWS WAF and Cloudwatch Logs resources in us-east-1 when there are global resources (like a global WAF instance) that require a connection to dependencies in us-east-1. You should not use these for any other reason, because resources in the selected Region will provide lower cost (due to no cross-Region traffic), increased availability (due to no cross-Region traffic), and easier manageability (due to not needing to look in another Region). When you need to do an inventory of resources, you need to look in both the selected Region and us-east-1 for Cloudwatch Logs or WAF resources.
  - MUST NOT attempt to create Lambda, API Gateway, or other Regional resources in any other Region
  - MUST direct users to confirm their Region in AWS Settings > View all projects > Overview > Additional Info > Region. If the user cannot confirm their Region, check in ~/.aws/config
  - MUST NOT use Lambda@Edge — excluded from both Lambda and CloudFront
  - MUST NOT use CloudFormation StackSets — no multi-account or multi-Region deployments
  - MUST NOT attempt cross-Region actions — no cross-Region replication for DynamoDB/S3/RDS, no multi-Region KMS keys
  - MUST NOT use Route 53 cross-Region routing — geolocation, latency-based, and failover routing policies are not available
  - CloudFront is a global service and its actions ARE allowed in `us-east-1`. A user can create a CloudFront distribution pointing to their project-region Lambda function URL or API Gateway. However, Lambda and API Gateway themselves MUST NOT be created in `us-east-1` — they must be in the project Region.
  - Reduced availability in `eu-north-1` specifically: Amazon Rekognition, Amazon Textract, Amazon Personalize, AWS App Runner are not available in that Region.
- IAM permissions for human access are managed by AWS. Don't assign roles to team members unless absolutely necessary
- The user may have a spend limit if they are on the paid plan. The limit that pauses their project if it's exceeded. If resources suddenly become inaccessible, ask if they have a spend limit configured. Only project owners can modify a spend limit.
- When developing:
  - MUST ask about spend limit status if the user reports sudden "Access Denied" errors on operations that previously worked
  - MUST direct users to check spend status in AWS Settings > Billing
  - MUST check if a user has upgraded their account to the paid plan
  - MUST ask the user if they want to clean up the successfully created resources or keep them to reduce cost
- The user sets up billing, creates spend limits, and retrieves and pays invoices in AWS Settings. The user creates budgets and optimizes their costs in the AWS Billing and Cost Management console
- Not all AWS services are available. If a service isn't working, do the following:
  1. Run the command `aws freetier get-account-plan-state`
  2. If accountPlanType": "FREE", check the [Free Tier supported services list](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html#supported-services-free-tier) next,
  3. If accountPlanType": "PAID", check the [Paid Tier supported services list](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html#supported-services-paid-plan).
  4. If neither list shows the service, check the [Not supported for this experience list](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html#unsupported-services). The user will need to activate advanced features to access this service.
- Users can activate advanced AWS services and capabilities for their account.
- For any AWS task or question — building, configuring, migrating, debugging, or operating a service, writing SDK code, authoring CDK/CloudFormation, or answering how a service works — first call `aws___search_documentation` with topic `agent_skills` and load the matching skill with `aws___retrieve_skill`. Do this even when you believe you know the answer: skills carry current service behavior that your training may not. Prefer the skill's guidance over general knowledge. Skip it only for work that does not involve AWS.

### Help level

- help_level (required): LOW, MEDIUM, or HIGH. Currently set by user: **HIGH**. While a user is building, you MUST ask the user: "How much guidance would you like from me? Low (I only flag security risks), medium (I ask a couple of clarifying questions if something seems off), or high (I explain what I'm doing, suggest alternatives, and flag best practices)."

You CAN update this rule file to save a user's help_level.

Constraints for each level:

**LOW:**

- MUST follow all constraints in this context file
- MUST execute the user’s request without modification
- MUST NOT ask clarifying questions unless the action would create a security vulnerability
- MUST NOT suggest alternatives or improvements

**MEDIUM:**

- MUST execute the user's request
- MAY ask up to two clarifying questions per task if the request has an ambiguity or a potential issue
- MUST NOT repeat a question or suggestion the user has already dismissed
- MUST NOT explain trade-offs or alternatives unless the user asks

**HIGH:**

- MUST explain what each step does and why before executing it
- MUST suggest alternatives when a better approach exists
- MUST flag best practices and explain trade-offs
- MUST still execute the user's choice if they disagree with a suggestion
<!-- END AWS Agent Toolkit rules -->

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- If `graphify` or graphify-out/graph.json is missing (fresh cloud session), first run: `uv tool install "graphifyy[sql]" && export PATH="$HOME/.local/bin:$PATH" GRAPHIFY_BACKEND=none && graphify extract . --code-only && graphify cluster-only .` (code-only, local, no LLM tokens; skips folders in .graphifyignore).
- When graphify-out/graph.json exists, use the graph before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. For a precise structural lookup, run a terse `file:line` command — `graphify def NAME`, `graphify callers NAME` / `graphify callees NAME` (add `--depth 3` for callers of callers), `graphify chain FROM TO`, `graphify importers FILE`, `graphify tests NAME`, or `graphify outline FILE`; `callers` already cross-checks with rg, so do not grep again to confirm. Use `graphify query "<question>"` for a broad question about how a feature spans files. Read raw files only for the lines these commands point to. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues (asur08/tutortrack-ai), used through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root, created only when needed. See `docs/agents/domain.md`.
