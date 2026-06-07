import os
import re

BLUEPRINTS = {
    'teacher': 'blueprints/teacher.py',
    'teacher_content': 'blueprints/teacher_content.py',
    'teacher_api': 'blueprints/teacher_api.py',
    'student': 'blueprints/student.py',
    'parent': 'blueprints/parent.py',
    'api': 'blueprints/api.py',
    'pages': 'blueprints/pages.py',
    'auth': 'blueprints/auth.py',
    'admin': 'blueprints/admin.py'
}

endpoint_map = {}

# 1. Extract all route function names from the blueprints
for bp_name, filepath in BLUEPRINTS.items():
    if not os.path.exists(filepath):
        print(f"[-] Missing: {filepath}")
        continue
        
    with open(filepath, 'r') as f:
        content = f.read()

    # Matches @route followed by def function_name(
    pattern = re.compile(r'@\w*\.?route\(.*?\)\s+(?:@[^\n]+\s+)*def\s+([a-zA-Z0-9_]+)\(', re.DOTALL | re.MULTILINE)
    matches = pattern.findall(content)
    
    for func_name in matches:
        endpoint_map[func_name] = f"{bp_name}.{func_name}"

print(f"[*] Found {len(endpoint_map)} routes to update.")

# 2. Search and replace in templates and python files
TARGET_DIRS = ['templates', 'blueprints', '.']
TARGET_EXTS = ['.html', '.py']

updated_count = 0

for root_dir in TARGET_DIRS:
    if not os.path.exists(root_dir):
        continue

    for subdir, _, files in os.walk(root_dir):
        for file in files:
            if not any(file.endswith(ext) for ext in TARGET_EXTS):
                continue
                
            filepath = os.path.join(subdir, file)
            
            # Skip this script and virtual environments
            if file == 'patch_url_for.py' or 'venv' in filepath or '.venv' in filepath:
                continue

            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()

            original_content = content

            for old_endpoint, new_endpoint in endpoint_map.items():
                # Matches url_for('endpoint' or url_for("endpoint" exactly
                # Will naturally ignore endpoints that are already prefixed
                pattern_single = r"url_for\(\s*'" + re.escape(old_endpoint) + r"'"
                pattern_double = r'url_for\(\s*"' + re.escape(old_endpoint) + r'"'

                content = re.sub(pattern_single, f"url_for('{new_endpoint}'", content)
                content = re.sub(pattern_double, f'url_for("{new_endpoint}"', content)

            if content != original_content:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f"[+] Updated: {filepath}")
                updated_count += 1

print(f"[*] Done. Updated {updated_count} files total.")