with open('app.py', 'r') as f:
    content = f.read()

api_route = '''

# --- Teacher Stats API for v0.dev Dashboard ---
@app.route('/api/teacher/stats')
@login_required
def teacher_stats():
    """Return aggregated stats for the teacher to feed the v0.dev Dashboard."""
    import traceback
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403
    
    try:
        courses = CourseClass.query.filter_by(user_id=current_user.id).all()
        course_ids = [c.id for c in courses]
        
        if not course_ids:
            return jsonify({
                "total_students": 0,
                "avg_attendance": 0,
                "syllabus_progress_pct": 0,
                "avg_test_score": 0
            })
        
        students = Student.query.filter(Student.course_id.in_(course_ids)).all()
        total_students = len(students)
        
        batch_ids = []
        for course in courses:
            for batch in course.batches:
                batch_ids.append(batch.id)
        
        if batch_ids and total_students > 0:
            total_sessions = ClassSession.query.filter(ClassSession.batch_id.in_(batch_ids)).count()
            if total_sessions > 0:
                present_count = Attendance.query.join(ClassSession).filter(
                    ClassSession.batch_id.in_(batch_ids),
                    Attendance.is_present == True
                ).count()
                avg_attendance = round((present_count / (total_sessions * total_students)) * 100, 1)
            else:
                avg_attendance = 0
        else:
            avg_attendance = 0
        
        total_topics = 0
        covered_topics = 0
        for course in courses:
            topics = course.topics
            total_topics += len(topics)
            covered_topics += sum(1 for t in topics if t.is_completed)
        
        syllabus_progress_pct = round((covered_topics / total_topics) * 100, 1) if total_topics > 0 else 0
        
        all_scores = []
        for student in students:
            for record in student.test_records:
                if record.total_marks > 0:
                    all_scores.append((record.marks_obtained / record.total_marks) * 100)
        
        avg_test_score = round(sum(all_scores) / len(all_scores), 1) if all_scores else 0
        
        return jsonify({
            "total_students": total_students,
            "avg_attendance": avg_attendance,
            "syllabus_progress_pct": syllabus_progress_pct,
            "avg_test_score": avg_test_score
        })
    except Exception as e:
        print(f"[TEACHER STATS ERROR] {e}")
        print(traceback.format_exc())
        return jsonify({"error": str(e)}), 500


'''

if "if __name__ == '__main__':" in content:
    content = content.replace(
        "if __name__ == '__main__':", api_route + "if __name__ == '__main__':")
    with open('app.py', 'w') as f:
        f.write(content)
    print('SUCCESS: Added /api/teacher/stats endpoint')
else:
    print('NOT FOUND: if __name__ block')
