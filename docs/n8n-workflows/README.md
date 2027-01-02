# TutorTrack n8n Workflows

11 importable workflows. Import each via **n8n UI → top-right menu → Import workflow → paste JSON**.

All polling workflows (04–14) require `N8N_INTERNAL_SECRET` on the Flask server and the same value set as
`REPLACE_WITH_N8N_INTERNAL_SECRET` in the HTTP Request node header. See the **Internal Token Setup** section below.

---

## Workflow 1 — Uptime Monitor (`01_uptime_monitor.json`)

Pings `/healthz` every 5 minutes. Emails you if the site is down.

**Setup:**
1. Import JSON
2. Open the **Email Alert** node → swap in your SMTP credential
3. Change `toEmail` if needed (currently `tutortrackerai@gmail.com`)
4. **Activate** the workflow

No env vars needed — runs fully inside n8n.

---

## Workflow 2 — Fee Notification (`02_fee_notification.json`)

Receives `fee_paid` and `fee_claimed` events from TutorTrack and emails the teacher.

**Setup:**
1. Import JSON
2. Open the **Send Email to Teacher** node → set your SMTP credential
3. **Activate** the workflow
4. Copy the **webhook URL** shown on the Webhook Trigger node — it looks like:
   ```
   https://n8n.thetutortrack.com/webhook/tutortrack-fee-event
   ```
   Then open the node's credential, choose **Header Auth**, and set the name to
   `X-TutorTrack-Secret` and the value to a long random text. Put the same text in the server's
   `.env` as `N8N_WEBHOOK_SECRET`. Without it, anyone who knows the address could send fake events.
5. Set this as `N8N_FEE_WEBHOOK` in your Hetzner `.env`:
   ```bash
   N8N_FEE_WEBHOOK=https://n8n.thetutortrack.com/webhook/tutortrack-fee-event
   ```
6. Restart Gunicorn: `sudo systemctl restart tutortrack`

**Payload fields available in n8n:**
| Field | Example |
|-------|---------|
| `event` | `fee_paid` or `fee_claimed` |
| `student_name` | `Aryan Sharma` |
| `teacher_email` | `teacher@example.com` |
| `teacher_name` | `Ms. Priya` |
| `amount_inr` | `1500.00` |
| `month_year` | `May 2026` |
| `class_name` | `Grade 8 — Mathematics` |
| `payment_id` | `pay_XXXXXX` (null for offline claims) |
| `ledger_id` | `42` |

---

## Workflow 3 — Sentry Error Alerts (`03_sentry_error_alerts.json`)

Receives Sentry webhooks on new issues and emails you.

**Setup:**
1. Import JSON
2. Set SMTP credential in the **Email Error Alert** node
3. **Activate** the workflow
4. In the webhook node, replace `REPLACE_WITH_LONG_RANDOM_TEXT` in the path with a long random text
   (Sentry cannot send a secret header, so the address itself is the secret). Copy the webhook URL:
   ```
   https://n8n.thetutortrack.com/webhook/tutortrack-sentry-<your random text>
   ```
5. In Sentry: **Project Settings → Integrations → Webhooks**
   - Add the URL above
   - Check **issue** events
   - Save

Only fires on `action=created` (new issues). Re-opens and resolves are silently dropped.

---

## SMTP Credential

All three workflows share SMTP. Create it once in n8n:

**n8n → Credentials → New → SMTP**

| Field | Value |
|-------|-------|
| Host | `smtp.gmail.com` (or your mail provider) |
| Port | `465` (SSL) or `587` (TLS) |
| User | your sending email |
| Password | Gmail app password (16-char, from Google Account → Security → App Passwords) |
| SSL/TLS | yes |

Then open each workflow and select this credential in the email nodes.

---

---

## Internal Token Setup (Workflows 04–14)

Workflows 04–14 poll private Flask endpoints protected by a shared secret.

### 1. Generate a secret on Hetzner

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

### 2. Add to Hetzner `.env`

```bash
N8N_INTERNAL_SECRET=<paste output here>
```

Restart: `sudo systemctl restart tutortrack`

### 3. Set in each n8n workflow

For every workflow that has an **HTTP Request** node:
1. Open the node
2. Find the Header `X-N8N-Internal-Token`
3. Replace `REPLACE_WITH_N8N_INTERNAL_SECRET` with the same value

---

## Workflow 4 — Overdue Fee Reminders (`04_overdue_fee_reminders.json`)

**Schedule:** Daily 9am IST  
**Endpoint:** `GET /api/n8n/overdue-fees`

Emails each parent (CC: teacher) for every unpaid `FeeLedger` row past its `due_date`.

**Setup:**
1. Import JSON
2. Set `X-N8N-Internal-Token` header value (see above)
3. Set SMTP credential in **Email parent** node
4. Activate

Optional: add `?days_overdue=3` to the URL to only email fees 3+ days overdue.

---

## Workflow 5 — Low AI Credit Warning (`05_low_credit_teachers.json`)

**Schedule:** Daily 9am IST  
**Endpoint:** `GET /api/n8n/low-credit-teachers`

Emails teachers with ≤ 3 AI credits remaining, nudging them to top up.

**Setup:**
1. Import JSON
2. Set `X-N8N-Internal-Token` header value
3. Set SMTP credential
4. Activate

Optional: add `?threshold=5` to lower the warning threshold to 5 credits.

---

## Workflow 6 — Weekly Revenue Report (`06_weekly_revenue_report.json`)

**Schedule:** Every Monday 8am IST  
**Endpoint:** `GET /api/n8n/revenue-summary?days=7`

Each teacher receives a weekly summary of confirmed payments collected in the past 7 days.

**Setup:**
1. Import JSON
2. Set `X-N8N-Internal-Token` header value
3. Set SMTP credential
4. Activate

---

## Workflow 7 — Admin Daily Digest (`07_admin_daily_digest.json`)

**Schedule:** Daily 8am IST  
**Endpoint:** `GET /api/n8n/daily-stats`

Single email to `tutortrackerai@gmail.com` with:
- Revenue confirmed today
- Total pending + overdue fees
- Active teacher and student counts
- Teachers with zero AI credits

**Setup:**
1. Import JSON
2. Set `X-N8N-Internal-Token` header value
3. Set SMTP credential
4. Change `toEmail` in **Email admin** node if needed
5. Activate

---

## Workflow 8 — Overdue Homework Alerts (`08_overdue_homework.json`)

**Schedule:** Daily 9am IST  
**Endpoint:** `GET /api/n8n/overdue-homework`

Emails each parent (CC: teacher) for every homework past its `due_date` that remains unsubmitted. Skips students with no parent email on file.

**Setup:**
1. Import JSON
2. Set `X-N8N-Internal-Token` header value
3. Set SMTP credential
4. Activate

---

## Workflow 9 — Upcoming Exam Reminders (`09_upcoming_exams.json`)

**Schedule:** Daily 7pm IST  
**Endpoint:** `GET /api/n8n/upcoming-exams?hours_ahead=24`

At 7pm each evening, emails parents (CC: teacher) about exams scheduled for the following day. The endpoint expands each exam into one row per enrolled student.

**Setup:**
1. Import JSON
2. Set `X-N8N-Internal-Token` header value
3. Set SMTP credential
4. Activate

---

## Workflow 14 — Inactive Students Alert (`14_inactive_students.json`)

**Schedule:** Every Friday 9am IST  
**Endpoint:** `GET /api/n8n/inactive-students?days=7`

Alerts teachers about students with no attendance records in the past 7 days (excludes dormant batches).

**Setup:**
1. Import JSON
2. Set `X-N8N-Internal-Token` header value
3. Set SMTP credential
4. Activate

---

## Workflow 15 — Plan Purchase Odoo Invoice, Email & WhatsApp (`15_plan_odoo_invoice.json`)

**Trigger:** Webhook from TutorTrack (`POST /webhook/tutortrack-plan-invoice`)

When a teacher purchases or upgrades a plan (via standard checkout or server-side Razorpay webhook), TutorTrack dispatches a `plan_purchased` event. This workflow:
1. Searches or creates the customer (`res.partner`) in Odoo.
2. Creates a customer tax invoice (`account.move` with `move_type='out_invoice'`).
3. Confirms/posts the invoice (`action_post`).
4. Downloads the official invoice PDF report from Odoo.
5. In parallel:
   - Sends an email to the teacher's inbox with the PDF invoice attached.
   - If the teacher has a WhatsApp phone number, uploads the PDF to Meta WhatsApp Cloud API and delivers the official invoice document directly to the teacher's WhatsApp!

**Setup:**
1. Import `docs/n8n-workflows/15_plan_odoo_invoice.json` into n8n.
2. In n8n, create an **Odoo Account Credential** (**Credentials → New → Odoo API**):
   - **URL**: `https://the-tutor-track.odoo.com`
   - **Database**: `the-tutor-track`
   - **Username**: API username / email
   - **API Key / Password**: `<your Odoo API key, kept only in the n8n credential store>`
3. Select this Odoo credential in all Odoo nodes (`Search Customer`, `Create Customer`, `Create Invoice`, `Confirm Invoice`).
4. In the **Send Invoice Email to Teacher** node, select your existing **SMTP** credential.
5. In your n8n environment variables (or node header expressions), ensure Meta WhatsApp Cloud API credentials are set:
   - `META_PHONE_NUMBER_ID` (or `PHONE_NUMBER_ID`)
   - `META_ACCESS_TOKEN` (or `WHATSAPP_ACCESS_TOKEN`)
6. **Activate** the workflow.
7. Give the webhook node the same **Header Auth** credential as workflow 02. Copy the webhook URL and set it in your server's `.env`:
   ```bash
   N8N_PLAN_INVOICE_WEBHOOK=https://n8n.thetutortrack.com/webhook/tutortrack-plan-invoice
   ```
8. Restart application: `sudo systemctl restart tutortrack`

**Payload fields received from TutorTrack:**
| Field | Example |
|---|---|
| `event` | `plan_purchased` |
| `user_id` | `12` |
| `teacher_name` | `Ms. Priya` |
| `teacher_email` | `priya@example.com` |
| `teacher_phone` | `+919876543210` |
| `plan_type` | `pro_lite` |
| `plan_title` | `Pro Lite` |
| `billing_cycle` | `monthly` or `annual` |
| `amount_inr` | `599.0` |
| `payment_id` | `pay_XXXXXXXXXXXXXX` |
| `order_id` | `order_XXXXXXXXXXXXXX` or `sub_XXXXXXXXXXXXXX` |
| `purchased_at` | `2026-11-16T12:00:00.000000+00:00` |

---

## Razorpay Webhook (server-side reliability)

For the fee flow to work even when the user's browser crashes, also configure the server-side Razorpay webhook:

1. Go to [Razorpay Dashboard → Webhooks](https://dashboard.razorpay.com/app/webhooks)
2. Add webhook:
   - **URL**: `https://thetutortrack.com/payment/razorpay-webhook`
   - **Events**: `payment.captured`, `order.paid`
   - **Secret**: generate a strong random string
3. Set in Hetzner `.env`:
   ```bash
   RAZORPAY_WEBHOOK_SECRET=<same secret from dashboard>
   ```
4. Restart: `sudo systemctl restart tutortrack`

## 16 — Plan expiry (`16_plan_expiry.json`)

Runs every night at 1 AM IST and calls `POST /api/n8n/plan-expiry` with the
`X-N8N-Internal-Token` header. The app emails teachers whose paid plan ends
within 3 days (once per end date) and moves plans whose paid period ended
more than a day ago to Starter. Add `?dry_run=1` to see who would be affected
without changing anything; run that once before turning the workflow on.

## 04 — Overdue fee reminders: schedule

`/api/n8n/overdue-fees` now returns each unpaid fee only on days 3, 7 and 14
after its due date, then never again, and counts a returned row as reminded.
No change is needed in the workflow itself.
