# TutorTrack AI: CI/CD Pipeline + WhatsApp Setup Guide

> **Context:** The GitHub Actions workflows and n8n notification JSON are already committed to `feature/hetzner-cicd-pipeline`. This guide covers everything you need to do manually to bring them online, plus setting up WhatsApp messaging for the entire app.

> **Estimated time:** 2-3 hours (excluding WhatsApp provider approval wait)

---

## Table of Contents

1. [Prerequisites Checklist](#1-prerequisites-checklist)
2. [Phase 1: Meta Business Account](#2-phase-1-meta-business-account)
3. [Phase 2: WhatsApp Provider Setup](#3-phase-2-whatsapp-provider-setup)
4. [Phase 3: Hetzner Server Preparation](#4-phase-3-hetzner-server-preparation)
5. [Phase 4: GitHub Secrets](#5-phase-4-github-secrets)
6. [Phase 5: n8n Workflow Import](#6-phase-5-n8n-workflow-import)
7. [Phase 6: Wildcard DNS for PR Previews](#7-phase-6-wildcard-dns-for-pr-previews)
8. [Phase 7: End-to-End Verification](#8-phase-7-end-to-end-verification)
9. [Phase 8: App-Wide WhatsApp Integration](#9-phase-8-app-wide-whatsapp-integration)
10. [Troubleshooting](#10-troubleshooting)

---

## 1. Prerequisites Checklist

Before starting, confirm you have:

- [ ] Hetzner VPS with SSH access (root or sudo user)
- [ ] Domain `thetutortrack.com` with DNS control
- [ ] GitHub repository with Actions enabled
- [ ] n8n instance running (self-hosted on Hetzner or cloud)
- [ ] A phone number dedicated to TutorTrack WhatsApp (cannot be your personal WhatsApp number)
- [ ] Business documents: PAN card, GSTIN (if registered), or business registration certificate
- [ ] A valid email address for Meta Business Account

---

## 2. Phase 1: Meta Business Account

**Why:** Required by every WhatsApp API provider. This is an admin portal, not a social media page.

### Step 1: Create Meta Business Account

1. Go to [business.facebook.com](https://business.facebook.com)
2. Click **Create Account**
3. Enter:
   - Business name: `TutorTrack` (or your registered business name)
   - Your name and business email
4. Complete verification with your email

### Step 2: Create a Basic Facebook Page

> Not strictly required by all BSPs, but Meta verification goes smoother with one.

1. From Meta Business Suite, click **Pages** in the left sidebar
2. Click **Create New Page**
3. Page name: `TutorTrack` or `TutorTrack AI`
4. Category: **Education** or **Education Website**
5. Add:
   - Profile picture (your logo)
   - Cover image
   - About text: 1-2 sentences describing TutorTrack
   - Website: `https://thetutortrack.com`
6. Publish the page. It does not need followers or regular posts.

### Step 3: Start Meta Business Verification (if required)

Some BSPs handle this for you. If you need to self-verify:

1. Go to **Business Settings** → **Security Centre**
2. Click **Start Verification**
3. Upload:
   - Business registration document (GSTIN certificate, Udyam registration, or PAN)
   - Phone number for OTP verification
   - Business address proof
4. Approval typically takes 1-3 business days

---

## 3. Phase 2: WhatsApp Provider Setup

Choose ONE path. Recommendation: **Path A for testing now, Path B for production.**

### Path A: Twilio Sandbox (Immediate Testing)

Use this to test all messaging flows today. No approval wait.

1. **Create Twilio account** at [twilio.com](https://www.twilio.com)
   - Sign up with email
   - Verify your phone number
   - Note your **Account SID** and **Auth Token** from the dashboard

2. **Activate WhatsApp Sandbox**
   - Go to **Messaging** → **Try it out** → **Send a WhatsApp message**
   - Twilio gives you a sandbox number (e.g., `+1 415 523 8886`)
   - Send the join code (e.g., `join <keyword>`) from your phone to that number
   - Anyone who needs to receive test messages must also send this join code

3. **Test sending a message**
   ```bash
   curl -X POST "https://api.twilio.com/2010-04-01/Accounts/<ACCOUNT_SID>/Messages.json" \
     --data-urlencode "From=whatsapp:+14155238886" \
     --data-urlencode "To=whatsapp:+91XXXXXXXXXX" \
     --data-urlencode "Body=TutorTrack test message" \
     -u "<ACCOUNT_SID>:<AUTH_TOKEN>"
   ```

4. **Limitations of sandbox:**
   - Only pre-registered numbers can receive messages
   - No message templates
   - Sandbox number, not your brand number
   - Good enough for development and flow testing

### Path B: Indian BSP (Production — Pick One)

These providers handle Meta verification, number registration, and template approval for you.

#### Option 1: Interakt (Recommended for EdTech)

1. Go to [interakt.shop](https://www.interakt.shop)
2. Sign up with business email
3. Choose a plan (starts at ~₹999/month)
4. During onboarding:
   - Connect your Meta Business Account
   - Register your WhatsApp phone number
   - Interakt handles the Meta approval process
5. After approval (1-3 days):
   - Get your **API Key** from Settings → Developer Settings
   - API endpoint: `https://api.interakt.ai/v1/public/message/`
6. Create message templates for:
   - Student onboarding welcome
   - Test score notification
   - Attendance report
   - Fee reminder
   - OTP verification

#### Option 2: AiSensy (Free Tier Available)

1. Go to [aisensy.com](https://www.aisensy.com)
2. Sign up → connect Meta Business Account
3. Free tier: 1,000 conversations/month
4. After approval:
   - API Key from dashboard
   - REST API for sending messages

#### Option 3: MSG91 (SMS + WhatsApp Combined)

1. Go to [msg91.com](https://msg91.com)
2. Sign up → verify with OTP
3. Add WhatsApp channel (they handle Meta approval)
4. Advantage: single provider for both SMS and WhatsApp
5. After approval:
   - Auth key from dashboard
   - Integrated flow API for both SMS and WhatsApp

### Message Template Guidelines

All providers require pre-approved templates for outbound messages. Prepare these templates:

| Template Name | Category | Sample Content |
|---------------|----------|----------------|
| `student_onboarding` | UTILITY | `Welcome to {{1}}! Your child {{2}} has been enrolled in {{3}}. Login: {{4}}` |
| `test_score_update` | UTILITY | `{{1}} scored {{2}}/{{3}} in {{4}} on {{5}}. View details: {{6}}` |
| `attendance_report` | UTILITY | `Attendance report for {{1}}: Present {{2}} days, Absent {{3}} days this month. Details: {{4}}` |
| `fee_reminder` | UTILITY | `Fee reminder for {{1}}: ₹{{2}} due by {{3}}. Pay now: {{4}}` |
| `otp_verification` | AUTHENTICATION | `Your TutorTrack verification code is {{1}}. Valid for 10 minutes.` |

> **Tip:** UTILITY templates have higher delivery rates and lower cost than MARKETING templates. Use UTILITY for all transactional messages.

---

## 4. Phase 3: Hetzner Server Preparation

### Step 1: Generate SSH Key Pair (if you don't have one)

On your local machine:

```bash
ssh-keygen -t ed25519 -C "tutortrack-deploy" -f ~/.ssh/tutortrack_deploy
```

This creates:
- `~/.ssh/tutortrack_deploy` (private key — goes to GitHub Secret)
- `~/.ssh/tutortrack_deploy.pub` (public key — goes to server)

### Step 2: Add Public Key to Server

```bash
ssh root@<HETZNER_IP> "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys" < ~/.ssh/tutortrack_deploy.pub
```

### Step 3: Verify SSH Access

```bash
ssh -i ~/.ssh/tutortrack_deploy root@<HETZNER_IP> "echo 'SSH works'"
```

### Step 4: Verify Deploy Scripts Exist on Server

The deploy scripts must be present at `/opt/tutortrack/deploy/` on the server. These were created in a previous session:

```bash
ssh root@<HETZNER_IP> "ls -la /opt/tutortrack/deploy/"
```

Expected files:
- `deploy.sh` — production deployment script
- `preview-create.sh` — creates PR preview environment
- `preview-destroy.sh` — tears down PR preview environment

If missing, copy them from the repo's `deploy/` directory:

```bash
scp -i ~/.ssh/tutortrack_deploy \
  deploy/deploy.sh \
  deploy/preview-create.sh \
  deploy/preview-destroy.sh \
  root@<HETZNER_IP>:/opt/tutortrack/deploy/
```

### Step 5: Verify Server Services

```bash
ssh root@<HETZNER_IP> "systemctl status tutortrack nginx"
```

Both should be active. If not, refer to `deploy/server-setup.sh` for initial server configuration.

---

## 5. Phase 4: GitHub Secrets

Go to your GitHub repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**

Add these 4 secrets:

### Secret 1: `HETZNER_HOST`

- **Value:** Your Hetzner VPS IP address (e.g., `49.12.xxx.xxx`)

### Secret 2: `HETZNER_SSH_KEY`

- **Value:** The FULL private key including headers

```bash
# Copy the private key to clipboard (macOS)
cat ~/.ssh/tutortrack_deploy | pbcopy
```

Paste the entire content. It must include:
```
-----BEGIN OPENSSH PRIVATE KEY-----
<key content>
-----END OPENSSH PRIVATE KEY-----
```

> **Important:** If you used `ed25519`, the key works as-is. If you used `rsa`, ensure it's in PEM format (starts with `-----BEGIN RSA PRIVATE KEY-----`). If it starts with `-----BEGIN OPENSSH PRIVATE KEY-----`, convert with: `ssh-keygen -p -m PEM -f ~/.ssh/tutortrack_deploy`

### Secret 3: `N8N_DEPLOY_SECRET`

Generate a random secret:

```bash
openssl rand -hex 32
```

Copy the output (e.g., `a1b2c3d4e5...64 hex chars`). Save this value — you'll use the same string in n8n.

### Secret 4: `N8N_DEPLOY_WEBHOOK_URL`

**Leave this empty for now.** You'll get the URL after importing the n8n workflow (Phase 5). Come back and add it after.

---

## 6. Phase 5: n8n Workflow Import

### Step 1: Open n8n

Navigate to your n8n instance dashboard.

### Step 2: Import the Workflow

1. Click **+ Add Workflow** (or the `+` button)
2. Click the `...` menu → **Import from File**
3. Select `deploy/n8n-deploy-workflow.json` from the repo
4. The workflow loads with 5 nodes:
   - **Deploy Webhook** — receives POST from GitHub Actions
   - **Validate Secret** — checks `X-Deploy-Secret` header
   - **Success?** — routes based on deploy status
   - **WhatsApp Success** — sends success notification
   - **WhatsApp Failure** — sends failure notification

### Step 3: Configure n8n Environment Variables

Go to **Settings** → **Variables** (or set as environment variables on your n8n host):

| Variable | Value | Where to Get It |
|----------|-------|-----------------|
| `N8N_DEPLOY_SECRET` | Same hex string from Phase 4, Secret 3 | You generated it with `openssl rand -hex 32` |
| `WHATSAPP_PHONE_ID` | Your WhatsApp Business phone number ID | From your BSP dashboard or Meta Cloud API |
| `WHATSAPP_NOTIFY_NUMBER` | Number to receive deploy alerts | Your phone number in international format: `+91XXXXXXXXXX` |

### Step 4: Configure WhatsApp Credentials in n8n

1. Click either WhatsApp node
2. Under **Credential**, click **Create New**
3. Enter your WhatsApp API credentials:
   - If using **Meta Cloud API**: Access Token from Meta Developer portal
   - If using **Twilio**: Account SID + Auth Token (and modify the node type to HTTP Request or Twilio node)
   - If using **Indian BSP**: API key from their dashboard (modify node to HTTP Request with their API endpoint)

> **Note:** The workflow JSON uses the native n8n WhatsApp node, which connects to Meta Cloud API directly. If you use a BSP, replace the WhatsApp nodes with HTTP Request nodes pointing to your BSP's API.

### Step 5: Activate and Get Webhook URL

1. Toggle the workflow **Active** (top-right switch)
2. Click the **Deploy Webhook** node
3. Copy the **Production URL** (looks like `https://your-n8n.com/webhook/tutortrack-deploy`)
4. **Go back to GitHub Secrets** (Phase 4) and add this URL as `N8N_DEPLOY_WEBHOOK_URL`

### Step 6: Test the Webhook

```bash
curl -X POST "https://your-n8n.com/webhook/tutortrack-deploy" \
  -H "Content-Type: application/json" \
  -H "X-Deploy-Secret: <YOUR_SECRET>" \
  -d '{"status": "success", "commit": "abc123", "ref": "main", "repo": "test/repo"}'
```

Expected: HTTP 200 response + WhatsApp message on your phone.

---

## 7. Phase 6: Wildcard DNS for PR Previews

### Step 1: Add DNS Record

In your DNS provider (Cloudflare, Route53, Namecheap, etc.), add:

| Type | Name | Value | TTL |
|------|------|-------|-----|
| **A** | `*.preview` | `<HETZNER_IP>` | 300 (or Auto) |

This makes `anything.preview.thetutortrack.com` resolve to your Hetzner server.

### Step 2: Verify DNS Propagation

Wait 2-5 minutes, then:

```bash
dig test.preview.thetutortrack.com +short
```

Should return your Hetzner IP address.

### Step 3: Nginx Wildcard Config on Server

Ensure nginx can handle wildcard subdomains. SSH into server and verify:

```bash
ssh root@<HETZNER_IP> "cat /etc/nginx/sites-enabled/tutortrack-preview.conf"
```

If missing, create:

```nginx
server {
    listen 80;
    server_name ~^(?<branch>.+)\.preview\.thetutortrack\.com$;

    location / {
        proxy_pass http://127.0.0.1:$branch_port;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

> The exact proxy config depends on how `preview-create.sh` assigns ports. Check that script for port mapping logic.

---

## 8. Phase 7: End-to-End Verification

### Test 1: Production Deploy Pipeline

1. **Merge the `feature/hetzner-cicd-pipeline` branch to `main`** (or push any commit to main)
2. Go to GitHub → **Actions** tab
3. Watch the **Production Deployment** workflow:
   - **Quick lint gate** — should pass (ruff check)
   - **Deploy to Hetzner** — should SSH and run deploy.sh
   - **Notify via n8n** — should trigger WhatsApp message
4. Check your phone for WhatsApp notification:
   - Success: `TutorTrack deployed successfully — Commit: <sha> — Branch: main`
   - Failure: `TutorTrack deploy FAILED — Commit: <sha>` with log path

### Test 2: PR Preview Environment

1. Create a test branch and push it:
   ```bash
   git checkout -b test/preview-check
   echo "# test" >> test-preview.md
   git add test-preview.md
   git commit -m "test: verify PR preview pipeline"
   git push -u origin test/preview-check
   ```
2. Open a PR against `main`
3. Watch the **Pull Request Previews** workflow in Actions tab:
   - Should run `preview-create.sh` on server
   - Should post a comment on the PR with the preview URL
4. Visit the preview URL: `http://test-preview-check.preview.thetutortrack.com`
5. **Close the PR** → workflow runs `preview-destroy.sh` → preview torn down

### Test 3: Failure Notification

1. Temporarily break the deploy (e.g., rename `deploy.sh` on server)
2. Push to main
3. Deploy step should fail
4. WhatsApp should send failure notification
5. Restore deploy.sh

### Verification Checklist

- [ ] Push to main triggers lint → deploy → notify
- [ ] Successful deploy sends WhatsApp success message
- [ ] Failed deploy sends WhatsApp failure message
- [ ] PR open creates preview and posts comment
- [ ] PR close destroys preview
- [ ] Preview URL resolves correctly
- [ ] Fork PRs are skipped (security gate)

---

## 9. Phase 8: App-Wide WhatsApp Integration

Once your WhatsApp provider is approved and working, integrate messaging across TutorTrack.

### Messaging Architecture

Create a provider-agnostic messaging layer so you can swap providers without touching business logic:

```
app/services/
  messaging/
    __init__.py          # WhatsAppService interface
    twilio_provider.py   # Twilio implementation
    bsp_provider.py      # BSP implementation (Interakt/AiSensy/MSG91)
    templates.py         # Message template definitions
```

### Integration Points in TutorTrack

| Feature | Trigger | Template |
|---------|---------|----------|
| **Parent Onboarding** | New student enrolled | `student_onboarding` |
| **OTP Login** | Parent requests login | `otp_verification` |
| **Test Score Update** | Teacher publishes results | `test_score_update` |
| **Attendance Report** | Daily/weekly schedule | `attendance_report` |
| **Fee Reminder** | Due date approaching | `fee_reminder` |
| **Deploy Notification** | GitHub Actions | (handled by n8n, separate) |

### Environment Variables for App

Add to your `.env` or server environment:

```bash
# WhatsApp Provider Config
WHATSAPP_PROVIDER=twilio          # or "interakt", "aisensy", "msg91", "meta"

# Twilio (if using Twilio)
TWILIO_ACCOUNT_SID=ACxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxx
TWILIO_WHATSAPP_FROM=+14155238886

# Interakt (if using Interakt)
INTERAKT_API_KEY=xxxxxxxxxx

# AiSensy (if using AiSensy)
AISENSY_API_KEY=xxxxxxxxxx

# MSG91 (if using MSG91)
MSG91_AUTH_KEY=xxxxxxxxxx

# Meta Cloud API (if using direct)
WHATSAPP_ACCESS_TOKEN=xxxxxxxxxx
WHATSAPP_PHONE_NUMBER_ID=xxxxxxxxxx
```

---

## 10. Troubleshooting

### GitHub Actions Issues

| Problem | Check |
|---------|-------|
| Workflow doesn't trigger | Is the branch correct? Is Actions enabled? Check `.github/workflows/` path. |
| SSH connection fails | Verify `HETZNER_HOST` and `HETZNER_SSH_KEY` secrets. Test SSH manually. |
| Deploy script fails | SSH into server, run `bash /opt/tutortrack/deploy/deploy.sh` manually. Check `/var/log/tutortrack-deploy.log`. |
| PR preview comment missing | Check `pull-requests: write` permission in workflow. Check if PR is from a fork (forks are skipped). |

### n8n Issues

| Problem | Check |
|---------|-------|
| Webhook returns 404 | Is workflow active? Is the URL correct (production vs test)? |
| Secret validation fails | Compare `N8N_DEPLOY_SECRET` in both GitHub and n8n. Must be identical. |
| WhatsApp message not sent | Check n8n execution log. Verify WhatsApp credentials and `WHATSAPP_NOTIFY_NUMBER` format. |

### WhatsApp Provider Issues

| Problem | Check |
|---------|-------|
| Messages not delivered | Is the template approved? Is the recipient number correct format (+91...)? |
| Template rejected | Review Meta's template guidelines. Avoid promotional language in UTILITY templates. |
| Rate limited | Check provider dashboard for limits. Scale up plan if needed. |
| "Number not registered" | The recipient must have WhatsApp installed on that number. |

### DNS Issues

| Problem | Check |
|---------|-------|
| Preview URL doesn't resolve | Run `dig <branch>.preview.thetutortrack.com`. Check wildcard A record. Wait for propagation. |
| Resolves but connection refused | Check nginx config on server. Check preview-create.sh created the app instance. |

---

## Quick Reference: All Secrets and Variables

### GitHub Repository Secrets

| Secret | Example Value |
|--------|---------------|
| `HETZNER_HOST` | `49.12.123.456` |
| `HETZNER_SSH_KEY` | `-----BEGIN OPENSSH PRIVATE KEY-----...` |
| `N8N_DEPLOY_WEBHOOK_URL` | `https://n8n.thetutortrack.com/webhook/tutortrack-deploy` |
| `N8N_DEPLOY_SECRET` | `a1b2c3d4...` (64 hex chars) |

### n8n Environment Variables

| Variable | Example Value |
|----------|---------------|
| `N8N_DEPLOY_SECRET` | Same as GitHub secret |
| `WHATSAPP_PHONE_ID` | `1234567890` |
| `WHATSAPP_NOTIFY_NUMBER` | `+919876543210` |

### DNS Records

| Type | Name | Value |
|------|------|-------|
| A | `*.preview` | `<HETZNER_IP>` |

---

*Last updated: 2026-05-29*
*Branch: `feature/hetzner-cicd-pipeline`*
