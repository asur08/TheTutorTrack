from app import db, Badge, StudentBadge
from datetime import datetime

def award_badge(student_profile_id, badge_code):
    """
    Awards a badge to a student if they don't already have it.
    """
    badge = Badge.query.filter_by(code=badge_code).first()
    if not badge:
        return False
        
    existing = StudentBadge.query.filter_by(
        student_profile_id=student_profile_id, 
        badge_id=badge.id
    ).first()
    
    if existing:
        return False
        
    new_award = StudentBadge(
        student_profile_id=student_profile_id,
        badge_id=badge.id,
        earned_at=datetime.utcnow()
    )
    db.session.add(new_award)
    db.session.commit()
    return True

def check_exam_badges(score_record):
    """
    Checks if a student earned any badges based on their exam score.
    """
    # Exam Ace: 100% marks
    if score_record.marks >= score_record.exam.total_marks:
        award_badge(score_record.student_id, 'exam_ace')
    
    # Participation badge could also be here
    award_badge(score_record.student_id, 'participation')

def check_fee_badges(ledger_record):
    """
    Checks if a student earned any badges based on fee payment.
    """
    # Early Bird: Paid before 10th of the month
    if ledger_record.status == 'confirmed' and datetime.now().day <= 10:
        award_badge(ledger_record.student_id, 'early_bird')
