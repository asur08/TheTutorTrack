
import os
import re

files = [
    '/Users/lakshmi/Documents/GitHub/TutorTrack AI/blueprints/teacher.py',
    '/Users/lakshmi/Documents/GitHub/TutorTrack AI/blueprints/teacher_api.py',
    '/Users/lakshmi/Documents/GitHub/TutorTrack AI/blueprints/student.py',
    '/Users/lakshmi/Documents/GitHub/TutorTrack AI/blueprints/parent.py'
]

for file_path in files:
    with open(file_path, 'r') as f:
        lines = f.readlines()
    
    new_lines = []
    found_imports = set()
    
    # First pass: find all "from app import ..." lines and collect models
    for line in lines:
        match = re.search(r'from app import (.*)', line)
        if match:
            items = [item.strip() for item in match.group(1).split(',')]
            found_imports.update(items)
            
    # Remove duplicates and sort
    imports_list = sorted(list(found_imports))
    
    # Second pass: remove those local imports and add to top
    insert_pos = 0
    for i, line in enumerate(lines):
        if 'bp = Blueprint' in line:
            insert_pos = i
            break
            
    top_import = f"from app import {', '.join(imports_list)}\n"
    
    for i, line in enumerate(lines):
        if re.search(r'from app import .*', line):
            new_lines.append("# Local import removed\n")
        else:
            new_lines.append(line)
            
    # Insert at top (after from flask...)
    new_lines.insert(insert_pos, top_import)
    
    with open(file_path, 'w') as f:
        f.writelines(new_lines)

print("Imports moved to top for all blueprints.")
