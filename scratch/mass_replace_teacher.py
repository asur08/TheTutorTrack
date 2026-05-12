
import re

file_path = '/Users/lakshmi/Documents/GitHub/TutorTrack AI/blueprints/teacher.py'
with open(file_path, 'r') as f:
    content = f.read()

# Replace CourseClass.query.filter_by(user_id=current_user.id).all()
content = content.replace('CourseClass.query.filter_by(user_id=current_user.id).all()', 
                          'CourseClass.query.filter(db.cast(CourseClass.user_id, db.String) == str(current_user.id)).all()')

# Replace if course.user_id != current_user.id:
content = re.sub(r'if ([\w\.]+)\.user_id != current_user\.id:', r'if str(\1.user_id) != str(current_user.id):', content)
content = re.sub(r'or ([\w\.]+)\.user_id != current_user\.id:', r'or str(\1.user_id) != str(current_user.id):', content)

# Replace if topic.course.user_id != current_user.id:
content = content.replace('if topic.course.user_id != current_user.id:', 'if str(topic.course.user_id) != str(current_user.id):')

# Replace if batch.course_class.user_id != current_user.id:
content = content.replace('if batch.course_class.user_id != current_user.id:', 'if str(batch.course_class.user_id) != str(current_user.id):')

# Replace if entry.teacher_id != current_user.id:
content = content.replace('if entry.teacher_id != current_user.id:', 'if str(entry.teacher_id) != str(current_user.id):')

# Replace if enrollment.course.user_id != current_user.id:
content = content.replace('if enrollment.course.user_id != current_user.id:', 'if str(enrollment.course.user_id) != str(current_user.id):')

# Replace if student.course.user_id != current_user.id:
content = content.replace('if student.course.user_id != current_user.id:', 'if str(student.course.user_id) != str(current_user.id):')

# Replace if b.course_class.user_id == current_user.id:
content = content.replace('b.course_class.user_id == current_user.id', 'str(b.course_class.user_id) == str(current_user.id)')

with open(file_path, 'w') as f:
    f.write(content)

print("Mass replacement complete for teacher.py")
