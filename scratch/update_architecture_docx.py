import os
import docx
from docx import Document
from docx.text.paragraph import Paragraph
from docx.oxml import OxmlElement
from docx.shared import Pt

def update_docx():
    doc_path = 'TutorTrack_AI_Architecture.docx'
    if not os.path.exists(doc_path):
        print(f"Error: {doc_path} not found.")
        return

    doc = Document(doc_path)
    print(f"Loaded {doc_path}. Total paragraphs: {len(doc.paragraphs)}, Total tables: {len(doc.tables)}")

    # 1. Clean up duplicate sections at the end of the document (paragraphs 286 to end)
    del_count = 0
    i = len(doc.paragraphs) - 1
    while i >= 0:
        p = doc.paragraphs[i]
        # Check if the paragraph belongs to the duplicate phase 4 additions
        if i >= 286 and (
            "9.11" in p.text or 
            "9.12" in p.text or 
            "16." in p.text or 
            "subscriptions table" in p.text or
            "Premium Empty States" in p.text or 
            "Teacher Quick-Actions" in p.text or 
            "Parent-Child Linking" in p.text or 
            "Testing & Verification" in p.text or 
            "Backdoor Testing" in p.text or 
            "Playwright Testing" in p.text or
            "In Phase 4, the platform underwent" in p.text or
            "Implemented high-fidelity 3D illustrations" in p.text or
            "A centralized command center" in p.text or
            "A structured 3-step onboarding" in p.text or
            "To maintain the integrity" in p.text or
            "Secure routes gated by" in p.text or
            "A suite of automated agents" in p.text
        ):
            p._element.getparent().remove(p._element)
            del_count += 1
        i -= 1
    print(f"Removed {del_count} duplicate paragraphs from the end.")

    # 2. Clean up duplicate subscription tables from previous runs
    t_del_count = 0
    for idx in range(len(doc.tables) - 1, -1, -1):
        if idx >= 60:
            table = doc.tables[idx]
            first_row = [c.text.strip() for c in table.rows[0].cells]
            first_cell_r1 = table.rows[1].cells[0].text.strip() if len(table.rows) > 1 else ''
            if first_row == ['Column', 'Type', 'Nullable', 'Default', 'Description'] and first_cell_r1 == 'id':
                table._element.getparent().remove(table._element)
                t_del_count += 1
    print(f"Removed {t_del_count} duplicate subscriptions tables.")

    # Cache styles using their ID keys
    style_h1 = doc.styles['Heading1']
    style_h2 = doc.styles['Heading2']
    style_h3 = doc.styles['Heading3']

    # 3. Find insertion points
    # We want to insert Section 9.11 and 9.12 before "10. AI Integration Deep Dive"
    p_10 = None
    p_10_idx = -1
    for idx, p in enumerate(doc.paragraphs):
        if p.text.strip() == "10. AI Integration Deep Dive":
            p_10 = p
            p_10_idx = idx
            break

    if not p_10:
        print("Error: Could not find paragraph '10. AI Integration Deep Dive'")
        return

    print(f"Found insertion point for Section 9.11 & 9.12 before paragraph {p_10_idx} ('{p_10.text}')")

    # Helper function to insert paragraph before a target paragraph
    def insert_para_before(target, text, style_obj=None):
        parent = target._element.getparent()
        new_p_el = OxmlElement('w:p')
        parent.insert(parent.index(target._element), new_p_el)
        new_p = Paragraph(new_p_el, target._parent)
        if text:
            new_p.text = text
        if style_obj:
            new_p.style = style_obj
        return new_p

    # Insert Section 9.11
    insert_para_before(p_10, "9.11 Value-Driven Monetization Strategy & Subscription Engine", style_h2)
    insert_para_before(p_10, "TutorTrack AI has successfully transitioned from a flat-rate pricing system to a high-fidelity Per-Student-Per-Month (PSPM) monetization model. This model directly aligns the platform's revenue with the scale of the independent tutoring centers using our services, ensuring a value-driven cost structure.", None)
    insert_para_before(p_10, "The core of this strategy is the Pro Plan, priced at ₹75 per student/month (PSPM), which grants teachers, students, and parents full access to the AI-powered portal suite, automated ledger tracking, class analytics, and progress reports.", None)
    insert_para_before(p_10, "From a strategic and marketing standpoint, TutorTrack AI is positioned not merely as an administrative utility but as a \"Premium Educational Asset.\" By establishing future pricing anchors at ₹149+, the platform is positioned as the \"Gold Standard\" for independent tutors. Two major value propositions drive this pitch:", None)
    insert_para_before(p_10, "1. The ROI of Time: By saving teachers approximately 8 hours per week in automated grading and monthly reporting (via the Vision OCR engine), the system saves teachers more than ₹10,000 in equivalent billable teaching hours. This makes the ₹75/student platform charge negligible compared to the massive administrative time savings.", None)
    insert_para_before(p_10, "2. The Professionalism Dividend: Tutors providing parents with a premium, real-time parent portal, automated attendance notifications, and automated billing receipts command a 20-30% premium on tuition fees.", None)
    insert_para_before(p_10, "From a technical architecture standpoint, the subscription engine relies on two main components:", None)
    insert_para_before(p_10, "- Student Count Engine: A server-side background cron job calculates platform usage by tallying the count of active unique student profiles linked to a teacher's batches in a given month.", None)
    insert_para_before(p_10, "- 90-Day Unlimited Trial: New teachers receive a 90-day trial with all premium features fully unlocked, allowing them to establish their rosters and invite parents prior to billing activation.", None)
    insert_para_before(p_10, "", None) # blank spacing

    # Insert Section 9.12
    insert_para_before(p_10, "9.12 Hardened Portal Infrastructure (Phase 4)", style_h2)
    insert_para_before(p_10, "In Phase 4, the platform underwent a comprehensive portal hardening cycle, establishing fallback mechanics, dynamic welcome widgets, and command utilities for the admin, teacher, student, and parent dashboards.", None)
    
    insert_para_before(p_10, "Premium Empty States", style_h3)
    insert_para_before(p_10, "Rather than blank panels, new users are greeted by high-fidelity 3D empty-state illustrations paired with context-specific onboarding Call-to-Actions (CTAs) that guide class creation, student enrollment, and batch setup.", None)
    
    insert_para_before(p_10, "Teacher Quick-Actions", style_h3)
    insert_para_before(p_10, "The Teacher Dashboard features a central command console for one-click access to critical daily actions: creating batches, scheduling classes, linking students, and managing the fee ledger.", None)
    
    insert_para_before(p_10, "Parent-Child Linking Wizard", style_h3)
    insert_para_before(p_10, "Parents benefit from a clean, 3-step onboarding wizard. By using a secure Family Access Code generated by the teacher, parents can link their portal accounts to their child's student record with zero manual verification friction.", None)
    insert_para_before(p_10, "", None)

    # 4. Find insertion point for "Testing & Verification Architecture" before "Appendix A — Complete API Endpoint Reference"
    p_app_a = None
    for p in doc.paragraphs:
        if p.text.strip().startswith("Appendix A — Complete API"):
            p_app_a = p
            break

    if not p_app_a:
        print("Error: Could not find paragraph 'Appendix A'")
        return

    print(f"Found insertion point for Section 16 before '{p_app_a.text}'")

    insert_para_before(p_app_a, "16. Testing & Verification Architecture", style_h1)
    insert_para_before(p_app_a, "To guarantee long-term stability and guard against regression across all four roles, TutorTrack features a dedicated automated testing pipeline.", None)
    
    insert_para_before(p_app_a, "Backdoor Testing Routes", style_h3)
    insert_para_before(p_app_a, "Secure testing routes gated by the APP_ENV=testing configuration environment variable allow automated agents to bypass regular OAuth authentication. This allows fast, deterministic state initialization for daily E2E tests without exposing security vectors in production.", None)
    
    insert_para_before(p_app_a, "Playwright Testing Bots", style_h3)
    insert_para_before(p_app_a, "A suite of automated Playwright test bots continuously simulates authentic student, parent, teacher, and superadmin behaviors. These bots verify key path accessibility, dashboard metrics, and interactive flows before new updates are promoted to production.", None)
    insert_para_before(p_app_a, "", None)

    # 5. Insert subscriptions table schema in Appendix B
    # Find Table 59
    quiz_table = doc.tables[59]
    print(f"Table 59 first cell is: '{quiz_table.rows[0].cells[0].text}'")

    # Let's insert the subscriptions table elements after Table 59 XML element
    parent_body = quiz_table._element.getparent()
    table_idx = parent_body.index(quiz_table._element)

    # Create Paragraph for Heading 3
    new_h3_el = OxmlElement('w:p')
    parent_body.insert(table_idx + 1, new_h3_el)
    new_h3 = Paragraph(new_h3_el, doc)
    new_h3.text = "subscriptions table"
    new_h3.style = style_h3

    # Create Paragraph for description
    new_desc_el = OxmlElement('w:p')
    parent_body.insert(table_idx + 2, new_desc_el)
    new_desc = Paragraph(new_desc_el, doc)
    new_desc.text = "Tracks active plan subscriptions, trial limits, and current billing periods per teacher (user_id)."

    # Create Table for the schema columns
    schema_table = doc.add_table(rows=10, cols=5)
    # Insert it after the description paragraph
    new_desc._element.addnext(schema_table._element)

    # Style the table cells
    headers = ['Column', 'Type', 'Nullable', 'Default', 'Description']
    rows_data = [
        ['id', 'INTEGER', 'No', 'auto', 'Primary key'],
        ['user_id', 'INTEGER', 'No', '-', 'Foreign key to users.id (Teacher)'],
        ['plan_id', 'INTEGER', 'No', '-', 'Foreign key to plans.id'],
        ['status', 'VARCHAR(50)', 'No', "'trialing'", 'Subscription status (trialing, active, past_due, canceled)'],
        ['trial_start', 'DATETIME', 'Yes', 'NULL', 'Start timestamp of the 90-day trial'],
        ['trial_end', 'DATETIME', 'Yes', 'NULL', 'End timestamp of the trial period'],
        ['current_period_start', 'DATETIME', 'Yes', 'NULL', 'Start of the current billing cycle'],
        ['current_period_end', 'DATETIME', 'Yes', 'NULL', 'End of the current billing cycle (invoice generated here)'],
        ['created_at', 'DATETIME', 'No', 'CURRENT_TIMESTAMP', 'Creation timestamp']
    ]

    # Populate headers
    hdr_cells = schema_table.rows[0].cells
    for col_idx, text in enumerate(headers):
        hdr_cells[col_idx].text = text
        for p in hdr_cells[col_idx].paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(10)

    # Populate rows
    for row_idx, r_data in enumerate(rows_data):
        row_cells = schema_table.rows[row_idx + 1].cells
        for col_idx, val in enumerate(r_data):
            row_cells[col_idx].text = val
            for p in row_cells[col_idx].paragraphs:
                for r in p.runs:
                    r.font.size = Pt(10)

    # Save document
    doc.save(doc_path)
    print("Successfully updated TutorTrack_AI_Architecture.docx!")

if __name__ == '__main__':
    update_docx()
