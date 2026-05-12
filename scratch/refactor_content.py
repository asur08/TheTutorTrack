
import os
import re

file_path = '/Users/lakshmi/Documents/GitHub/TutorTrack AI/blueprints/teacher_content.py'
with open(file_path, 'r') as f:
    lines = f.readlines()

new_lines = []
found_imports = set()

# Constants to exclude from top-level imports
EXCLUDE_CONSTANTS = {'SUPABASE_HOMEWORK_BUCKET', 'ALLOWED_UPLOAD_EXTENSIONS'}

for line in lines:
    match = re.search(r'from app import (.*)', line)
    if match:
        items = [item.strip() for item in match.group(1).split(',')]
        found_imports.update(items)

# Remove excluded constants
found_imports = found_imports - EXCLUDE_CONSTANTS

imports_list = sorted(list(found_imports))
insert_pos = 0
for i, line in enumerate(lines):
    if 'bp = Blueprint' in line:
        insert_pos = i + 1
        break

top_import = f"from app import {', '.join(imports_list)}\n"

for line in lines:
    if re.search(r'from app import .*', line):
        new_lines.append("    # Local import removed\n")
    else:
        # Replace constants usage
        line = line.replace('SUPABASE_HOMEWORK_BUCKET', "current_app.config['SUPABASE_HOMEWORK_BUCKET']")
        line = line.replace('ALLOWED_UPLOAD_EXTENSIONS', "current_app.config['ALLOWED_UPLOAD_EXTENSIONS']")
        new_lines.append(line)

new_lines.insert(insert_pos, top_import)

with open(file_path, 'w') as f:
    f.writelines(new_lines)

print("Teacher content refactored.")
