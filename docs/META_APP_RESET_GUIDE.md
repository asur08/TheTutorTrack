# Meta App: Delete and Redo Guide (TutorTrack WhatsApp)

Goal: delete the old Meta app, build a fresh one, and plug it into TutorTrack.
Your code uses the **WhatsApp Cloud API** (`graph.facebook.com`), so the new app is a WhatsApp app inside your business portfolio.

## What gets deleted and what survives

| Thing | Deleting the app does what? |
|---|---|
| The Meta app (App ID, App Secret) | Gone |
| Access tokens made with that app | Stop working |
| Webhook set-up on the app | Gone |
| Your WhatsApp Business Account (WABA) | **Survives** (it belongs to the business portfolio) |
| Your phone number and templates | **Survive** (they belong to the WABA) |
| Business portfolio, Facebook Page | Survive |

So you do NOT need to re-register the number or redo template approvals. You only reconnect them to a new app.

---

## Part 0: Save things first (10 min)

You must be an **Admin** of the business portfolio. Check at business.facebook.com → Business Settings → Users → People.

Write these down somewhere safe:

1. **WABA ID**: Business Settings → Accounts → WhatsApp accounts → click it. Or the old app → WhatsApp → API Setup.
2. **Phone Number ID** (the same screen).
3. **Template names** (WhatsApp Manager → Message templates). Your code expects these names:
   `parent_auth_otp`, `parent_class_invite`, `student_family_code_welcome`, `fee_payment_reminder`, `fee_payment_confirmed`, `homework_reminder`, `upcoming_exam_reminder`, `monthly_learning_progress`, `attendance_absent_alert`
4. Your current server settings (open your server `.env` and copy it somewhere safe).

---

## Part 1: Delete the old app

1. Go to **developers.facebook.com** → **My Apps**.
2. Open the old app.
3. Left menu: **App settings → Basic**.
4. Scroll to the bottom → **Delete app**.
5. Type your Facebook password if asked, then confirm.

Then clean up the business portfolio:

6. Go to **business.facebook.com → Business Settings → Accounts → Apps**.
7. If the old app is still listed, select it → **Remove**.
8. Go to **Users → System users**. Delete the old system user (its token is dead anyway).

Check: the app list is empty and the WhatsApp account is still under **Accounts → WhatsApp accounts**.

> If "Delete app" is greyed out: you are not an Admin of the app, or it is still linked to something. Remove yourself from the blocker shown on the page, or ask the other Admin.

---

## Part 2: Create the new app

1. developers.facebook.com → **My Apps → Create App**.
2. Name: `TutorTrack WhatsApp` (any name works).
3. Contact email: your business email.
4. Use case: choose **Connect with customers through WhatsApp**.
5. **Business portfolio**: pick your TutorTrack portfolio. Do not skip this. It is what ties the app to your business.
6. Click **Create app**.

Copy these from **App settings → Basic**:

- **App ID** → `META_APP_ID`
- **App secret** (click Show) → `META_APP_SECRET`

Also fill in on that page: Privacy Policy URL (`https://thetutortrack.com/privacy`, use your real one), App icon, Category = Education.

---

## Part 3: Connect your existing WhatsApp number

1. In the new app → **WhatsApp → API Setup**.
2. In the dropdowns, choose your **existing** WhatsApp Business Account and phone number.
   **Do NOT create a new test account**. A new one has no templates and no real number.
3. Copy:
   - **Phone number ID** → `META_PHONE_NUMBER_ID`
   - **WhatsApp Business Account ID** → `META_WABA_ID`

---

## Part 4: Make a permanent token (important)

The token on the API Setup page expires in 24 hours. Do NOT use it. Make a permanent one:

1. business.facebook.com → **Business Settings → Users → System users → Add**.
2. Name: `tutortrack-api`, Role: **Admin**. Create.
3. Click **Add assets** and give this system user **Full control** of:
   - **Apps** → your new app
   - **WhatsApp accounts** → your WABA
4. Click **Generate token**:
   - App: the new app
   - Expiry: **Never**
   - Tick: `whatsapp_business_messaging` and `whatsapp_business_management`
5. Copy the token now. It is shown once. → `META_ACCESS_TOKEN`

Quick test (replace values; run on your own machine):

```bash
curl "https://graph.facebook.com/v22.0/<PHONE_NUMBER_ID>?access_token=<TOKEN>"
```

If it prints the number's details, the token works.

---

## Part 5: Update the server settings

On your server's `.env`, set these (see `.env.example`):

```bash
WHATSAPP_PROVIDER=meta
META_APP_ID=...
META_APP_SECRET=...
META_ACCESS_TOKEN=...
META_PHONE_NUMBER_ID=...
META_WABA_ID=...
META_VERIFY_TOKEN=pick-a-long-random-string
VERIFY_TOKEN=pick-a-long-random-string   # same value as above
META_API_VERSION=v22.0
```

**Delete these old leftovers if they exist.** The code reads them FIRST and they will override your new values:

- `PHONE_NUMBER_ID`
- `META_WHATSAPP_ACCESS_TOKEN`
- `WHATSAPP_ACCESS_TOKEN`
- `WHATSAPP_PHONE_NUMBER_ID`
- any old `VERIFY_TOKEN`

Then restart the app so it reads the new values.

---

## Part 6: Connect the webhook

This is where most failures happen, so go slowly.

1. Make sure your site is live and the new settings are loaded (Part 5 done and restarted).
2. New app → **WhatsApp → Configuration → Webhook → Edit**.
3. **Callback URL**: `https://thetutortrack.com/api/whatsapp/webhook`
4. **Verify token**: exactly the same as `VERIFY_TOKEN` in your `.env`.
5. Click **Verify and save**.
6. Under **Webhook fields**, click **Manage** and turn on **Subscribe** for:
   - `messages` (required: parents' replies)
   - `message_template_status_update` (nice to have: template approvals)
7. Subscribe the app to your WABA (one command, once):

```bash
curl -X POST "https://graph.facebook.com/v22.0/<WABA_ID>/subscribed_apps" \
  -H "Authorization: Bearer <META_ACCESS_TOKEN>"
```

Check it worked:

```bash
curl "https://graph.facebook.com/v22.0/<WABA_ID>/subscribed_apps" \
  -H "Authorization: Bearer <META_ACCESS_TOKEN>"
```

You should see your new app's name in the list.

### Two traps in the current code (worth knowing)

- **Wrong verify token gives a silent failure.** In `blueprints/whatsapp_api.py:1475-1477`, when the token does not match, the code still answers `200 "OK"` instead of an error. Meta then says "Callback URL or verify token couldn't be validated" with no clue why. If you see that message, the token in `.env` and in Meta do not match, or the server was not restarted.
- **Wrong App Secret blocks all incoming messages.** The code checks every incoming message's signature with `META_APP_SECRET` (`whatsapp_api.py:476-500`). If you leave the OLD secret in `.env`, every webhook is rejected with 403. The new app has a NEW secret.

---

## Part 7: Go live

A new app starts in **Development mode**. Real parents will not get messages properly until it is **Live**.

1. App Dashboard top bar: switch **App mode** to **Live**. Meta asks for a Privacy Policy URL and category (set in Part 2).
2. If Meta asks for **Business verification**, do it at Business Settings → Security Centre (documents like GST certificate, Udyam or PAN; takes 1 to 3 working days). Without it, you have low daily message limits.
3. Because the app is for your OWN business (not for other companies), you normally do **not** need full App Review. If Meta asks for it, you only need `whatsapp_business_messaging` and `whatsapp_business_management`.

---

## Part 8: Test everything (in this order)

1. **Token**: the Part 4 curl test prints your number's details.
2. **Webhook handshake**: Part 6 step 5 shows a green tick.
3. **Incoming**: send "Hi" from your phone to the TutorTrack number. Check app logs for `[WHATSAPP WEBHOOK] raw=`.
4. **Outgoing text**: use the app's own invite or send-access-link button for a test student (use your own number).
5. **Templates**: trigger one OTP (`parent_auth_otp`). Confirm the template shows **Approved** in WhatsApp Manager first.

---

## If something fails

| What you see | Most likely cause | Fix |
|---|---|---|
| "Callback URL or verify token couldn't be validated" | Verify token mismatch, or server not restarted, or site not reachable | Match `VERIFY_TOKEN` exactly, restart, open the callback URL in a browser (should say OK) |
| Webhook saves but no messages arrive | App not subscribed to the WABA, or `messages` not ticked | Part 6 steps 6 and 7 |
| Messages arrive but app does nothing (403 in logs) | Old `META_APP_SECRET` | Put the new App secret |
| `Invalid OAuth access token` (error 190) | Token expired or from the old app | Make a new system user token (Part 4) |
| `(#100) ... does not exist or missing permissions` | System user lacks WABA or app asset | Add assets with Full control (Part 4 step 3) |
| `(#131030) recipient not in allowed list` | App still in Development mode or test number | Part 7 |
| `(#132001) template does not exist` | Template name or language mismatch | Check name and language in WhatsApp Manager |
| Still using old values | Old env vars override new ones | Remove the leftovers listed in Part 5 |
| Rate or "pair rate limit" errors | New number, low tier | Needs Business verification; sends scale up over time |

If you hit an error not on this list, send me the exact error text (hide the token) and the line from the server log, and I will trace it in the code.
