"""
AI tool routes: quiz generation, question bank generation/regeneration, and
worksheet assignment with PDF overlay.

Routes
------
POST /ai/generate_quiz/<topic_id>          generate_ai_quiz
POST /api/ai/questions/generate            generate_ai_questions
POST /api/ai/questions/regenerate-single   regenerate_single_question
POST /api/ai/questions/assign              assign_ai_questions
"""
import datetime
import os
import uuid

from flask import current_app, jsonify, request
from flask_login import current_user, login_required

from app import (
    AIGeneratedSet, Batch, DashboardBatch, GeneratedQuestion,
    Homework, HomeworkStatus, Quiz, Topic, db, supabase_client,
)
from app.helpers import safe_commit
from app.plan_limits import AI_CREDIT_COSTS
from app.services.data_scoping_service import DataScopingService
from services.ai_service import AIUnavailableError, InsufficientCreditsError, call_gemini

from . import bp, logger


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _upload_pdf_bytes(file_bytes: bytes, filename: str):
    """Upload PDF bytes to Supabase (or local fallback).

    Returns ``resource_url`` string, or ``None`` on complete failure.
    """
    import hashlib
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    resource_url = None
    if supabase_client:
        try:
            supabase_path = f"{file_hash}/{filename}"
            supabase_client.storage.from_(
                current_app.config['SUPABASE_HOMEWORK_BUCKET']
            ).upload(
                path=supabase_path,
                file=file_bytes,
                file_options={"content-type": "application/pdf"},
            )
            res_signed = supabase_client.storage.from_(
                current_app.config['SUPABASE_HOMEWORK_BUCKET']
            ).create_signed_url(path=supabase_path, expires_in=31536000)
            if isinstance(res_signed, dict) and "signedURL" in res_signed:
                resource_url = res_signed["signedURL"]
            elif isinstance(res_signed, str):
                resource_url = res_signed
            else:
                res_pub = supabase_client.storage.from_(
                    current_app.config['SUPABASE_HOMEWORK_BUCKET']
                ).get_public_url(supabase_path)
                resource_url = res_pub if isinstance(res_pub, str) else res_pub.get("publicURL")
        except Exception:
            logger.exception("Supabase upload failed for generated worksheet PDF")

    if not resource_url:
        upload_dir = os.path.join(
            current_app.config.get('UPLOAD_FOLDER', 'uploads'), 'homework'
        )
        os.makedirs(upload_dir, exist_ok=True)
        local_filepath = os.path.join(upload_dir, filename)
        with open(local_filepath, 'wb') as f:
            f.write(file_bytes)
        resource_url = f"/uploads/homework/{filename}"

    return resource_url


def _build_worksheet_pdf_payload(ai_set, batch, due_date_str: str, total_marks: int) -> dict:
    """Construct the CanvaPDFOverlayUtility payload dict for a worksheet."""
    pdf_payload = {
        "styles": {
            "worksheet_title": {
                "font_name": "Helvetica-Bold",
                "font_size": 18,
                "color": "#7C3AED",
                "alignment": 1,
                "space_after": 15,
            },
            "meta_label": {"font_name": "Helvetica-Bold", "font_size": 10, "color": "#374151"},
            "meta_value": {"font_name": "Helvetica", "font_size": 10, "color": "#1F2937"},
            "question_header": {
                "font_name": "Helvetica-Bold",
                "font_size": 11,
                "color": "#7C3AED",
                "space_before": 12,
                "space_after": 4,
            },
            "question_prompt": {
                "font_name": "Helvetica",
                "font_size": 10,
                "color": "#1F2937",
                "leading": 14,
                "space_after": 8,
            },
            "option_style": {
                "font_name": "Helvetica",
                "font_size": 9,
                "color": "#4B5563",
                "leading": 12,
                "space_after": 4,
            },
            "sub_question_prompt": {
                "font_name": "Helvetica-Bold",
                "font_size": 9.5,
                "color": "#374151",
                "space_before": 6,
                "space_after": 4,
            },
            "lines_style": {
                "font_name": "Courier",
                "font_size": 9,
                "color": "#9CA3AF",
                "space_after": 10,
            },
        },
        "story": [],
    }

    pdf_payload["story"].append({
        "type": "paragraph",
        "text": f"ASSIGNMENT: {ai_set.topic_name.upper()}",
        "style": "worksheet_title",
    })
    batch_display_name = getattr(batch, 'name', None) or getattr(batch, 'batch_name', 'Main Batch')
    pdf_payload["story"].append({
        "type": "table",
        "col_widths": [85, 160, 75, 175],
        "style": {"cell_style": "meta_value", "show_border": True, "grid_color": "#E5E7EB"},
        "data": [
            ["Batch Name:", f"{batch_display_name}", "Due Date:", f"{due_date_str}"],
            ["Student Name:", "________________________", "Max Marks:", f"{total_marks} Marks"],
        ],
    })
    pdf_payload["story"].append({"type": "spacer", "height": 15})

    for idx, q in enumerate(ai_set.questions, 1):
        q_elements = [
            {
                "type": "paragraph",
                "text": (
                    f"Question {idx} [{q.question_type.upper().replace('_', ' ')}]"
                    f" - ({q.marks_weight} Marks)"
                ),
                "style": "question_header",
            },
            {
                "type": "paragraph",
                "text": q.prompt.replace('\n', '<br/>'),
                "style": "question_prompt",
            },
        ]

        if q.question_type == 'mcq' and q.options:
            for opt_idx, opt in enumerate(q.options):
                prefix = chr(65 + opt_idx)
                q_elements.append({
                    "type": "paragraph",
                    "text": f"[ &nbsp; ] &nbsp; {prefix}. {opt}",
                    "style": "option_style",
                })
            q_elements.append({"type": "spacer", "height": 10})
        elif q.question_type == 'case_study' and q.sub_questions:
            for sub_idx, sub in enumerate(q.sub_questions, 1):
                q_elements.append({
                    "type": "paragraph",
                    "text": f"&nbsp;&nbsp;{idx}.{sub_idx}. {sub.get('prompt', '')}",
                    "style": "sub_question_prompt",
                })
                q_elements.append({
                    "type": "paragraph",
                    "text": (
                        "&nbsp;&nbsp;" + "_" * 80
                        + "<br/>&nbsp;&nbsp;" + "_" * 80
                    ),
                    "style": "lines_style",
                })
        else:
            q_elements.append({
                "type": "paragraph",
                "text": "_" * 90 + "<br/>" + "_" * 90 + "<br/>" + "_" * 90,
                "style": "lines_style",
            })

        q_elements.append({"type": "spacer", "height": 10})
        pdf_payload["story"].append({"type": "keep_together", "content": q_elements})

    return pdf_payload


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@bp.route('/ai/generate_quiz/<int:topic_id>', methods=['POST'])
@login_required
def generate_ai_quiz(topic_id):
    if current_user.role not in ('teacher', 'admin'):
        return jsonify({'error': 'Unauthorized'}), 403

    topic = Topic.query.get_or_404(topic_id)
    # C7 IDOR fix: Topic -> CourseClass (topic.course) must belong to caller.
    if not topic.course or str(topic.course.user_id) != str(current_user.id):
        return jsonify({'error': 'Unauthorized'}), 403

    subject = topic.course.subject or 'Education'
    prompt = f"""
    Generate a 5-question multiple choice quiz for the topic: '{topic.name}'.
    The subject is related to '{subject}'.
    Return ONLY a JSON list of objects with the following structure:
    [
      {{
        "question": "Question text here?",
        "options": ["Option A", "Option B", "Option C", "Option D"],
        "answer": "Option A"
      }}
    ]
    Ensure one of the options matches the answer exactly.
    """

    try:
        import json
        json_text = call_gemini(
            current_user, prompt,
            credits=AI_CREDIT_COSTS['quiz_generation'],
            response_mime_type="application/json",
        )
        quiz_data = json.loads(json_text)

        quiz = Quiz.query.filter_by(topic_id=topic_id).first()
        if quiz:
            quiz.content = quiz_data
        else:
            quiz = Quiz(topic_id=topic_id, title=f"Quiz: {topic.name}", content=quiz_data)
            db.session.add(quiz)

        if not safe_commit():
            return jsonify({'error': 'Failed to save quiz'}), 500
        return jsonify({'success': True, 'quiz_id': quiz.id})

    except InsufficientCreditsError as e:
        return jsonify({'error': str(e)}), 402
    except AIUnavailableError:
        return jsonify({'error': 'AI configuration missing (GEMINI_API_KEY).'}), 500
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Quiz generation failed'}), 500


@bp.route('/api/ai/questions/generate', methods=['POST'])
@login_required
def generate_ai_questions():
    if current_user.role not in ('teacher', 'admin'):
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        import json
        data = request.get_json() or {}
        batch_id = data.get('batch_id')
        topic_name = data.get('topic_name')
        question_type = data.get('question_type', 'mcq')
        count = int(data.get('count', 3))
        difficulty = data.get('difficulty', 'medium')
        cognitive_level = data.get('cognitive_level', 'applying')

        if not topic_name:
            return jsonify({'error': 'topic_name is required'}), 400
        if count < 1 or count > 10:
            return jsonify({'error': 'Count must be between 1 and 10'}), 400

        batch = None
        if batch_id:
            batch = Batch.query.get(batch_id)
            if batch:
                if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
                    return jsonify({'error': 'Batch not found or unauthorized'}), 403
            else:
                batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
                if not batch:
                    return jsonify({'error': 'Batch not found or unauthorized'}), 404

        prompt = f"""
        You are an expert NCERT Curriculum Designer and Pedagogical Expert.
        Generate exactly {count} {question_type} questions on the topic '{topic_name}'.
        Target difficulty level: '{difficulty}'.
        Cognitive alignment target: '{cognitive_level}'.

        Format requirements:
        1. If the type is 'case_study', each question MUST contain:
           - A real-world mathematical/scientific scenario background passage (100-200 words) inside the main 'prompt'.
           - exactly 3 sub-questions related to the passage, returned in the 'sub_questions' JSON list. Each sub-question must have:
             - 'prompt': the sub-question text.
             - 'correct_answer': clear correct answer or grading key.
             - 'step_by_step_solution': clear step-by-step resolution.
        2. If the type is 'mcq', the question MUST have:
           - 'prompt': the question text.
           - 'options': an array of exactly 4 strings.
           - 'correct_answer': the exact text of the correct option (which MUST match one of the options).
           - 'step_by_step_solution': clear explanation.
        3. If the type is 'short_answer' or 'numerical', the question MUST have:
           - 'prompt': the question text.
           - 'options': null.
           - 'correct_answer': clear correct answer text or numeric value.
           - 'step_by_step_solution': clear step-by-step solving steps.
        4. Each question must have a 'marks_weight' (integer, usually 1 for MCQ, 3 for Short/Numerical, 5 for Case Study).

        Return ONLY a JSON object with a single root key 'questions' containing a list of question objects with this schema:
        {{
          "questions": [
            {{
              "question_type": "{question_type}",
              "prompt": "prompt text here",
              "options": ["option 1", "option 2", "option 3", "option 4"] or null,
              "correct_answer": "correct answer",
              "step_by_step_solution": "step by step solution",
              "sub_questions": [
                {{
                  "prompt": "sub-question prompt",
                  "correct_answer": "sub-question answer",
                  "step_by_step_solution": "sub-question solution"
                }},
                ...
              ] or null,
              "marks_weight": 5
            }}
          ]
        }}
        Do not wrap the response in markdown blocks. Return raw JSON.
        """

        json_text = call_gemini(
            current_user, prompt,
            credits=count * AI_CREDIT_COSTS['question_per_item'],
            response_mime_type="application/json",
        )
        result = json.loads(json_text)
        questions_list = result.get('questions', [])

        if not questions_list:
            return jsonify({'error': 'Failed to generate questions: empty response'}), 500

        ai_set = AIGeneratedSet(
            teacher_id=current_user.id,
            batch_id=batch_id,
            topic_name=topic_name,
            cognitive_level=cognitive_level,
        )
        db.session.add(ai_set)
        db.session.flush()

        saved_questions = []
        for q in questions_list:
            gen_q = GeneratedQuestion(
                set_id=ai_set.id,
                question_type=q.get('question_type', question_type),
                prompt=q.get('prompt', ''),
                options=q.get('options'),
                correct_answer=q.get('correct_answer', ''),
                step_by_step_solution=q.get('step_by_step_solution', ''),
                sub_questions=q.get('sub_questions'),
                marks_weight=int(q.get('marks_weight', 5 if question_type == 'case_study' else 3)),
            )
            db.session.add(gen_q)
            db.session.flush()
            saved_questions.append({
                'id': gen_q.id,
                'question_type': gen_q.question_type,
                'prompt': gen_q.prompt,
                'options': gen_q.options,
                'correct_answer': gen_q.correct_answer,
                'step_by_step_solution': gen_q.step_by_step_solution,
                'sub_questions': gen_q.sub_questions,
                'marks_weight': gen_q.marks_weight,
            })

        if not safe_commit():
            return jsonify({'error': 'Failed to save generated questions'}), 500

        return jsonify({
            'success': True,
            'set_id': ai_set.id,
            'topic_name': topic_name,
            'cognitive_level': cognitive_level,
            'questions': saved_questions,
        }), 200

    except InsufficientCreditsError as e:
        return jsonify({'error': str(e)}), 402
    except AIUnavailableError:
        return jsonify({'error': 'AI configuration missing (GEMINI_API_KEY).'}), 500
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"[AI GENERATE ERROR] {e}", exc_info=True)
        return jsonify({'error': 'Failed to generate questions. Please try again.'}), 500


@bp.route('/api/ai/questions/regenerate-single', methods=['POST'])
@login_required
def regenerate_single_question():
    if current_user.role not in ('teacher', 'admin'):
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        import json
        data = request.get_json() or {}
        set_id = data.get('set_id')
        question_id = data.get('question_id')
        instructions = data.get('instructions', '').strip()

        if not set_id or not question_id:
            return jsonify({'error': 'set_id and question_id are required'}), 400

        ai_set = AIGeneratedSet.query.filter_by(id=set_id, teacher_id=current_user.id).first()
        if not ai_set:
            return jsonify({'error': 'Set not found or unauthorized'}), 404

        question = GeneratedQuestion.query.filter_by(id=question_id, set_id=set_id).first()
        if not question:
            return jsonify({'error': 'Question not found in the specified set'}), 404

        prompt = f"""
        You are an expert NCERT Curriculum Designer.
        Generate a SINGLE question on the topic '{ai_set.topic_name}' of type '{question.question_type}'.

        Additional teacher guidelines or instructions to follow strictly:
        '{instructions or "Make sure it is clean and highly engaging."}'

        Format requirements:
        1. If the type is 'case_study', the question MUST contain:
           - A real-world mathematical/scientific scenario background passage (100-200 words) inside the main 'prompt'.
           - exactly 3 sub-questions related to the passage, returned in the 'sub_questions' JSON list. Each sub-question must have:
             - 'prompt': the sub-question text.
             - 'correct_answer': clear correct answer or grading key.
             - 'step_by_step_solution': clear step-by-step resolution.
        2. If the type is 'mcq', the question MUST have:
           - 'prompt': the question text.
           - 'options': an array of exactly 4 strings.
           - 'correct_answer': the exact text of the correct option (which MUST match one of the options).
           - 'step_by_step_solution': clear explanation.
        3. If the type is 'short_answer' or 'numerical', the question MUST have:
           - 'prompt': the question text.
           - 'options': null.
           - 'correct_answer': clear correct answer text or numeric value.
           - 'step_by_step_solution': clear step-by-step solving steps.
        4. The question must have a 'marks_weight' (integer, usually 1 for MCQ, 3 for Short/Numerical, 5 for Case Study).

        Return ONLY a JSON object representing the question, matching this schema:
        {{
          "question_type": "{question.question_type}",
          "prompt": "prompt text here",
          "options": ["option 1", "option 2", "option 3", "option 4"] or null,
          "correct_answer": "correct answer",
          "step_by_step_solution": "step by step solution",
          "sub_questions": [
            {{
              "prompt": "sub-question prompt",
              "correct_answer": "sub-question answer",
              "step_by_step_solution": "sub-question solution"
            }},
            ...
          ] or null,
          "marks_weight": 5
        }}
        Do not wrap the response in markdown blocks. Return raw JSON.
        """

        json_text = call_gemini(
            current_user, prompt,
            credits=AI_CREDIT_COSTS['question_regenerate'],
            response_mime_type="application/json",
        )
        q = json.loads(json_text)

        question.question_type = q.get('question_type', question.question_type)
        question.prompt = q.get('prompt', '')
        question.options = q.get('options')
        question.correct_answer = q.get('correct_answer', '')
        question.step_by_step_solution = q.get('step_by_step_solution', '')
        question.sub_questions = q.get('sub_questions')
        question.marks_weight = int(
            q.get('marks_weight', 5 if question.question_type == 'case_study' else 3)
        )

        if not safe_commit():
            return jsonify({'error': 'Failed to save regenerated question'}), 500

        return jsonify({
            'success': True,
            'question': {
                'id': question.id,
                'question_type': question.question_type,
                'prompt': question.prompt,
                'options': question.options,
                'correct_answer': question.correct_answer,
                'step_by_step_solution': question.step_by_step_solution,
                'sub_questions': question.sub_questions,
                'marks_weight': question.marks_weight,
            },
        }), 200

    except InsufficientCreditsError as e:
        return jsonify({'error': str(e)}), 402
    except AIUnavailableError:
        return jsonify({'error': 'AI configuration missing (GEMINI_API_KEY).'}), 500
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"[AI REGENERATE ERROR] {e}", exc_info=True)
        return jsonify({'error': 'Failed to regenerate question. Please try again.'}), 500


@bp.route('/api/ai/questions/assign', methods=['POST'])
@login_required
def assign_ai_questions():
    if current_user.role not in ('teacher', 'admin'):
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        data = request.get_json() or {}
        set_id = data.get('set_id')
        batch_id = data.get('batch_id')
        due_date_str = data.get('due_date')
        generate_worksheet_pdf = data.get('generate_worksheet_pdf', True)

        if not set_id or not batch_id or not due_date_str:
            return jsonify({'error': 'set_id, batch_id, and due_date are required'}), 400

        batch = Batch.query.get(batch_id)
        if batch:
            if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
                return jsonify({'error': 'Batch not found or unauthorized'}), 403
            real_batch = batch
        else:
            db_batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
            if not db_batch:
                return jsonify({'error': 'Batch not found or unauthorized'}), 404
            batch = db_batch
            real_batch = Batch.query.filter_by(id=batch_id).first()
            # A dashboard batch number can match someone else's real batch:
            # only use it when this teacher may use that batch.
            if real_batch and not DataScopingService.has_resource_access(current_user, Batch, real_batch.id):
                real_batch = None

        # Homework needs a real batch with students. Without one this used to
        # crash with a server error after building the PDF (plan A8).
        if not real_batch:
            return jsonify({'error': 'Please pick a batch with students before assigning this homework.'}), 400

        ai_set = AIGeneratedSet.query.filter_by(id=set_id, teacher_id=current_user.id).first()
        if not ai_set:
            return jsonify({'error': 'Set not found or unauthorized'}), 404

        try:
            due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'Invalid date format. Expected YYYY-MM-DD'}), 400

        # Apply any in-flight question edits from the payload
        for eq in data.get('questions', []):
            qid = eq.get('id')
            if qid:
                q_rec = GeneratedQuestion.query.filter_by(id=qid, set_id=set_id).first()
                if q_rec:
                    if 'prompt' in eq:
                        q_rec.prompt = eq['prompt']
                    if 'options' in eq:
                        q_rec.options = eq['options']
                    if 'correct_answer' in eq:
                        q_rec.correct_answer = eq['correct_answer']
                    if 'step_by_step_solution' in eq:
                        q_rec.step_by_step_solution = eq['step_by_step_solution']
                    if 'marks_weight' in eq:
                        q_rec.marks_weight = int(eq['marks_weight'])

        if not safe_commit():
            return jsonify({'error': 'Failed to save question edits'}), 500

        # Build and upload worksheet PDF
        resource_url = None
        file_hash = None

        if generate_worksheet_pdf:
            total_marks = sum(q.marks_weight for q in ai_set.questions)
            pdf_payload = _build_worksheet_pdf_payload(ai_set, batch, due_date_str, total_marks)

            margins = {"top": 130, "bottom": 70, "left": 50, "right": 50}
            template_source = os.path.join(
                current_app.static_folder, 'pdf', 'worksheet_template.pdf'
            )
            from utils.pdf_overlay import CanvaPDFOverlayUtility

            try:
                overlay_engine = CanvaPDFOverlayUtility(
                    template_source=template_source,
                    output_destination=None,
                    margins=margins,
                )
                pdf_buffer = overlay_engine.render(pdf_payload)
                file_bytes = pdf_buffer.getvalue()

                import hashlib
                file_hash = hashlib.sha256(file_bytes).hexdigest()
                filename = f"worksheet_{uuid.uuid4().hex[:12]}.pdf"
                resource_url = _upload_pdf_bytes(file_bytes, filename)
            except Exception:
                logger.exception("Failed to compile or save PDF worksheet")
                return jsonify({'error': 'PDF compilation failed. Please try again.'}), 500

        # Create Homework record on the real batch
        if real_batch:
            hw = Homework(
                batch_id=real_batch.id,
                title=f"AI Assignment: {ai_set.topic_name}",
                description=f"AI Generated homework assignment on topic: {ai_set.topic_name}.",
                due_date=due_date,
                resource_url=resource_url,
                topic_name=ai_set.topic_name,
                file_hash=file_hash,
            )
            db.session.add(hw)
            db.session.flush()

            for student in getattr(real_batch, 'students', []):
                db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))

        if not safe_commit():
            return jsonify({'error': 'Failed to assign homework'}), 500

        return jsonify({
            'success': True,
            'homework_id': hw.id,
            'resource_url': resource_url,
            'message': f'Homework assigned successfully to {len(real_batch.students)} student(s).',
        }), 200

    except Exception as e:
        db.session.rollback()
        current_app.logger.error("[AI ASSIGN ERROR] %s", e, exc_info=True)
        return jsonify({'error': 'Failed to assign homework. Please try again.'}), 500
