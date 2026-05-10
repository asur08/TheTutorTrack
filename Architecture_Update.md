# TutorTrack AI: Architectural Update (May 2026)
*Theme: Value-Driven Monetization & Platform Hardening*

## 1. Monetization Strategy: Per-Student-Per-Month (PSPM)
The platform is transitioning from a flat-rate teacher model to a high-fidelity tiered PSPM model. This aligns our revenue directly with the value we provide as the teacher's student base grows.

### Updated Pricing Tiers:
| Tier | Price (PSPM) | Target Audience | Key Features |
| :--- | :--- | :--- | :--- |
| **Standard** | ₹149 | Independent Tutors | Full AI Suite (OCR + Quizzes), Parent Portal, Fee Ledger. |
| **Enterprise** | ₹249 | Coaching Institutes | Custom Branding, Multi-Tutor Dashboards, Priority Support. |

### Technical Implications (Database Layer):
- **`subscriptions` table**: Tracks active plan per teacher (`user_id`).
- **`fee_ledger` logic**: Remained as-is for student fee collection, but the teacher's subscription billing will now count `active_students` in the linked batches to generate the monthly platform invoice.


## 2. Marketing Head's Insights (Strategic Positioning)
*Authored by: Head of Marketing*

"We have successfully moved TutorTrack AI from a 'utility tool' to a **'Premium Educational Asset.'** By pricing at ₹149+, we anchor ourselves as the 'Gold Standard' for independent tutors. 

**Value Propositions for the Pitch:**
1. **The ROI of Time**: A teacher saving 8 hours a week on grading and reporting (via our Vision OCR) effectively earns back ₹10,000+ in billable teaching hours. The ₹149/student fee is negligible compared to this gain.
2. **The Professionalism Dividend**: Tutors using a cinematic, AI-powered portal can command higher tuition fees from parents, often increasing their own revenue by 20-30%."

## 3. Financial Layer: Automated Scaling
- **Student Count Engine**: A background cron job now calculates the platform usage based on unique student profiles linked to a teacher's batches.
- **Trial Management**: Teachers receive a **15-day Unlimited Trial** (all AI features active) before they are prompted to select a PSPM tier.

---
*Note: This content is the updated source for the master architecture documentation.*
