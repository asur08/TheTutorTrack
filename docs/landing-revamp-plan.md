# Landing page revamp plan (thetutortrack.com)

**Goal:** make the page feel like it was made by people who know tuition in Kerala. Right now it reads like a tidy template.
**Scope:** `templates/landing.html`, plus the nav and footer in `templates/base_public.html`. The app pages and the pricing page are not part of this.
**Method:** the unslop skill (credit: Damir Sokolovsky, CC BY 4.0). Ideas from Details.so, Osmo, Annnimate, Smooothy and Awwwards, rebuilt in our own code. No paid code is copied.

---

## 1. Direction (needs your OK)

| | |
|---|---|
| Product | Helps Indian home tutors and small coaching centres run batches: attendance, fees, WhatsApp updates to parents, and Quest Maps for students |
| Character | Warm, practical, a little playful |
| World | An evening tuition room: ruled notebooks, red pen, fee receipt book, WhatsApp chat |
| Moments | (1) A hero visitors can try themselves. (2) The Quest Map drawn as a real path |
| Signature | A teacher's red-pen circle around a score (like "18/20"), used in only 3–4 places |

Keep the current cream, green and orange colours, the Instrument Sans font and the section order. Exception: "Refer & earn" moves lower.

## 2. Rules for the whole page

- Quiet background; the colour and craft go into the two moments only.
- Movement only when it shows something true about the product. No auto-sliding, no bouncing, no floating. Respect "reduce motion" settings.
- No made-up numbers, quotes or logos. Proof comes only from you.
- No new libraries except Smooothy (needs your OK). GSAP is already on the page.

## 3. Section by section

| # | Section | Today | Revamp | Idea from |
|---|---|---|---|---|
| 1 | **Hero** | AI photo carousel with fake app cards on top | **Try-it demo, built in code:** a small batch register. Tap "Present" next to a student, and a parent's WhatsApp message slides in ("Rohan was present today · Optics quiz 18/20"), with a red-pen circle around 18/20. A fee figure counts up (₹ collected this month). Works without tapping too: it plays once on load. | Lexi's World (Awwwards): the visitor makes it happen. Osmo "Number Odometer" |
| 2 | **Fact strip** | "30 days / WhatsApp / Kochi, IN" in typewriter font | Removed. The demo says it better | unslop |
| 3 | **Portals** | 4 AI stock photos in equal boxes | Desktop: 4 compact cards, each showing a small crop of that role's real screen. Phone: drag slider instead of 4 tall stacked photos | Smooothy |
| 4 | **Features** | 8 identical boxes with icon, text and 2 tags each | 2 large moments (WhatsApp updates, Quest Map path drawn on scroll) + a simple checklist of the other 6. No icon tiles or tag pairs | Pedagogia Parma (Awwwards): notebook style. Annnimate scroll reveal |
| 5 | **Weekly workflow** | 3 text columns | A tuition-week timeline (Mon prep → class → Sat fees) that fills in as you scroll, written like a notebook page | Osmo "Step-by-step Timeline" |
| 6 | **Pricing** | No prices shown; says "SaaS" | Show the real plans and prices (pulled from the same `PLANS` settings the pricing page uses), one clear offer, a link to full pricing | Details.so pricing sections |
| 7 | **Free trial** | Repeats the hero | Merged into pricing and the final call-to-action | unslop |
| 8 | **Refer & earn** | 3rd on page + in top menu | Moved near the bottom as one short strip; removed from the top menu | — |
| 9 | **Contact** | "Talk to the founders", but no founders shown | Founder name(s) and a real photo, a short personal note, a WhatsApp link | ORABC (Awwwards): human, hand-made feel |
| 10 | **Footer** | Dead social buttons, "Kochi" repeated | Remove dead buttons; say "Kochi" once | unslop |

**Throughout:** remove the "00 / 01 /" numbered labels and most of the typewriter font. Vary section layouts so no two in a row look alike. Rewrite copy in a tutor's voice (fee day, WhatsApp groups, board exams).

## 4. What I need from you before building

1. **OK on the direction** in section 1.
2. **OK to add Smooothy** (a small free slider tool). This is a new library, so your project rules need your yes.
3. **One offer:** is it "30-day free trial", "free Starter plan", or "free up to 10 students"? The page and Google's page data currently disagree.
4. **Real proof (optional):** founder name(s) and a photo, plus 1–3 real tutor quotes or numbers. If you skip this, those spots are left out rather than faked.

## 5. Build order

1. Groundwork: shared styles, the red-pen circle as an SVG, remove the numbered labels and typewriter tags.
2. Hero try-it demo (desktop + simplified phone version).
3. Features moments + Quest Map path.
4. Workflow timeline, Portals slider.
5. Pricing with real plans, merge trial, move referral, contact, footer.
6. Copy pass across the page.
7. Motion pass (GSAP, one easing curve, reduced-motion fallback).
8. Checks: unslop checklist, desktop + phone screenshots before/after, existing Playwright visual tests updated, page speed not worse than today.

Each step is a separate commit on the working branch. Nothing goes live until you review.

**Rough size:** 2–3 working sessions. The hero demo is the biggest single piece.
