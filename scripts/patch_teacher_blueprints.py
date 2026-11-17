import os
import re

TARGETS = [
    'blueprints/teacher.py',
    'blueprints/teacher_content.py',
    'blueprints/teacher_api.py'
]

# Every missing reference cataloged in the summary
APP_SYMBOLS = [
    'db', 'CourseClass', 'Batch', 'Student', 'Topic', 'MasterSyllabus',
    'DashboardBatch', 'SyllabusTopic', 'Enrollment', 'StudentProfile',
    'StudentRoster', 'StudentPost', 'TestRecord', 'Homework', 'HomeworkStatus',
    'User', 'supabase_client', 'SUPABASE_HOMEWORK_BUCKET', '_generate_family_code',
    'Exam', 'Score', 'ClassSession', 'Attendance', 'Quiz', 'StudyResource',
    'ALLOWED_UPLOAD_EXTENSIONS', 'gemini_client', 'genai_types', 'send_smart_email',
    'check_teacher_onboarding', 'ClassSchedule', 'FeeLedger', 'TestScore', 'QuizAttempt',
    'parse_ist', 'to_utc', 'to_ist', 'get_ai_service_config'
]

for filepath in TARGETS:
    if not os.path.exists(filepath):
        print(f"[-] Missing: {filepath}")
        continue

    with open(filepath, 'r') as f:
        content = f.read()

    # 1. Fix logger
    content = content.replace('app.logger', 'current_app.logger')

    # 2. Inject current_app
    if 'current_app' not in content:
        content = re.sub(r'(from flask import [^\n]+)', r'\1, current_app', content, count=1)

    # 3. Inject os into teacher_content.py
    if 'teacher_content.py' in filepath and 'import os' not in content:
        content = "import os\n" + content

    lines = content.split('\n')
    new_lines = []
    i = 0

    while i < len(lines):
        line = lines[i]
        new_lines.append(line)

        # Detect function definitions (routes or helpers)
        if line.strip().startswith('def ') and line.rstrip().endswith(':'):
            func_body_lines = []
            indent = len(line) - len(line.lstrip())
            body_indent = " " * (indent + 4)

            # Scan function body limits
            j = i + 1
            while j < len(lines):
                next_line = lines[j]
                if next_line.strip() and (len(next_line) - len(next_line.lstrip())) <= indent:
                    break
                func_body_lines.append(next_line)
                j += 1

            body_text = "\n".join(func_body_lines)

            # Match symbols used in this specific function
            used = [sym for sym in APP_SYMBOLS if re.search(r'\b' + sym + r'\b', body_text)]

            if used:
                import_stmt = f"{body_indent}from app import {', '.join(used)}"
                # Prevent duplicate injections if script is run twice
                if import_stmt.strip() not in body_text:
                    new_lines.append(import_stmt)

        i += 1

    with open(filepath, 'w') as f:
        f.write('\n'.join(new_lines))
    print(f"[+] Patched: {filepath}")
