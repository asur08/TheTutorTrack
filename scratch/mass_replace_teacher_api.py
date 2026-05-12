
import re

file_path = '/Users/lakshmi/Documents/GitHub/TutorTrack AI/blueprints/teacher_api.py'
with open(file_path, 'r') as f:
    content = f.read()

# Replace if course and course.user_id == current_user.id:
content = content.replace('course.user_id == current_user.id', 'str(course.user_id) == str(current_user.id)')

# Replace if record.course.user_id != current_user.id:
content = content.replace('record.course.user_id != current_user.id', 'str(record.course.user_id) != str(current_user.id)')

# Replace if course.user_id != current_user.id:
content = content.replace('course.user_id != current_user.id', 'str(course.user_id) != str(current_user.id)')

# Replace if fee.course.user_id != current_user.id:
content = content.replace('fee.course.user_id != current_user.id', 'str(fee.course.user_id) != str(current_user.id)')

# Replace Enrollment.query.filter_by(student_id=current_user.id
content = content.replace('Enrollment.query.filter_by(student_id=current_user.id', 
                          'Enrollment.query.filter(db.cast(Enrollment.student_id, db.String) == str(current_user.id)')

# Replace StudentProfile.query.filter_by(parent_id=current_user.id
content = content.replace('StudentProfile.query.filter_by(parent_id=current_user.id', 
                          'StudentProfile.query.filter(db.cast(StudentProfile.parent_id, db.String) == str(current_user.id)')

# Replace StudentRoster.query.filter_by(student_id=current_user.id
content = content.replace('StudentRoster.query.filter_by(student_id=current_user.id', 
                          'StudentRoster.query.filter(db.cast(StudentRoster.student_id, db.String) == str(current_user.id)')

with open(file_path, 'w') as f:
    f.write(content)

print("Mass replacement complete for teacher_api.py")
