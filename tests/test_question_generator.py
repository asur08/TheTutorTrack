import pytest
from unittest.mock import MagicMock
from app import db, User, CourseClass, Batch, AIGeneratedSet, GeneratedQuestion, Homework, HomeworkStatus, DashboardBatch
import datetime
import json

def test_ai_question_generator_flow(client, db, monkeypatch):
    # 1. Setup mock Gemini client
    mock_gemini = MagicMock()
    mock_response_generate = MagicMock()
    
    # Mocking questions response JSON matching the schema
    mock_response_generate.text = json.dumps({
        "questions": [
            {
                "question_type": "mcq",
                "prompt": "What is the derivative of sin(x)?",
                "options": ["cos(x)", "-cos(x)", "sin(x)", "-sin(x)"],
                "correct_answer": "cos(x)",
                "step_by_step_solution": "The derivative of sin(x) with respect to x is cos(x).",
                "marks_weight": 1
            },
            {
                "question_type": "mcq",
                "prompt": "Solve: integrate cos(x) dx.",
                "options": ["sin(x) + C", "-sin(x) + C", "cos(x) + C", "-cos(x) + C"],
                "correct_answer": "sin(x) + C",
                "step_by_step_solution": "The integral of cos(x) is sin(x) + C.",
                "marks_weight": 1
            }
        ]
    })
    
    mock_gemini.models.generate_content.return_value = mock_response_generate
    
    import app
    import blueprints.teacher_content
    monkeypatch.setattr(app, "gemini_client", mock_gemini)
    monkeypatch.setattr(blueprints.teacher_content, "gemini_client", mock_gemini)

    # 2. Setup mock data (teacher, course, batch)
    client.application.config['UPLOAD_FOLDER'] = 'uploads'
    teacher = User.query.filter_by(username='teacher_ai_gen@test.com').first()
    if not teacher:
        teacher = User(username='teacher_ai_gen@test.com', password_hash='hash', role='teacher', ai_credits=10)
        db.session.add(teacher)
        db.session.commit()
    else:
        teacher.ai_credits = 10
        db.session.commit()

    course = CourseClass.query.filter_by(user_id=teacher.id).first()
    if not course:
        course = CourseClass(grade_level=10, subject='Mathematics', user_id=teacher.id, class_code='MATH10')
        db.session.add(course)
        db.session.commit()
        
    batch = Batch.query.filter_by(course_class_id=course.id).first()
    if not batch:
        batch = Batch(name='Calculus 101', course_class_id=course.id)
        db.session.add(batch)
        db.session.flush()
        
        db_batch = DashboardBatch(id=batch.id, teacher_id=teacher.id, batch_name='Calculus 101', subject='Mathematics')
        db.session.add(db_batch)
        db.session.commit()
    else:
        db_batch = DashboardBatch.query.filter_by(id=batch.id).first()
        if not db_batch:
            db_batch = DashboardBatch(id=batch.id, teacher_id=teacher.id, batch_name='Calculus 101', subject='Mathematics')
            db.session.add(db_batch)
            db.session.commit()

    # Login as teacher
    with client.session_transaction() as sess:
        sess['_user_id'] = str(teacher.id)

    # 3. Test: POST Generate draft questions
    payload = {
        "batch_id": batch.id,
        "topic_name": "Derivatives & Integrals",
        "question_type": "mcq",
        "count": 2,
        "difficulty": "medium",
        "cognitive_level": "applying"
    }
    
    resp = client.post('/api/ai/questions/generate', json=payload)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['success'] is True
    assert len(data['questions']) == 2
    assert data['questions'][0]['prompt'] == "What is the derivative of sin(x)?"
    
    # Check credit deduction (1 credit per question, so 10 - 2 = 8 credits)
    db.session.refresh(teacher)
    assert teacher.ai_credits == 8

    set_id = data['set_id']
    question_id = data['questions'][0]['id']

    # 4. Test: Single question regeneration mocking
    mock_response_regen = MagicMock()
    mock_response_regen.text = json.dumps({
        "question_type": "mcq",
        "prompt": "What is d/dx of tan(x)?",
        "options": ["sec^2(x)", "cosec^2(x)", "tan^2(x)", "sec(x)"],
        "correct_answer": "sec^2(x)",
        "step_by_step_solution": "d/dx tan(x) = sec^2(x).",
        "marks_weight": 1
    })
    mock_gemini.models.generate_content.return_value = mock_response_regen

    regen_payload = {
        "set_id": set_id,
        "question_id": question_id,
        "instructions": "Make it about tan(x) derivative"
    }

    resp_regen = client.post('/api/ai/questions/regenerate-single', json=regen_payload)
    assert resp_regen.status_code == 200
    data_regen = resp_regen.get_json()
    assert data_regen['success'] is True
    assert data_regen['question']['prompt'] == "What is d/dx of tan(x)?"

    # Check credit deduction again (8 - 1 = 7 credits)
    db.session.refresh(teacher)
    assert teacher.ai_credits == 7

    # 5. Test: Assign worksheet and save PDF
    assign_payload = {
        "set_id": set_id,
        "batch_id": batch.id,
        "due_date": "2026-06-15",
        "generate_worksheet_pdf": True,
        "questions": [
            {
                "id": question_id,
                "prompt": "What is d/dx of tan(x)? [Edited Prompt]",
                "options": ["sec^2(x)", "cosec^2(x)", "tan^2(x)", "sec(x)"],
                "correct_answer": "sec^2(x)",
                "step_by_step_solution": "Explanation"
            }
        ]
    }

    resp_assign = client.post('/api/ai/questions/assign', json=assign_payload)
    assert resp_assign.status_code == 200
    data_assign = resp_assign.get_json()
    assert data_assign['success'] is True
    assert data_assign['resource_url'] is not None
    assert "worksheet" in data_assign['resource_url']

    # Verify that homework was created in DB
    hw = Homework.query.filter_by(batch_id=batch.id).order_by(Homework.id.desc()).first()
    assert hw is not None
    assert hw.topic_name == "Derivatives & Integrals"
    assert hw.resource_url == data_assign['resource_url']

    print("ALL AI QUESTION GENERATOR TESTS PASSED SUCCESSFULLY.")
