"""Service to handle Institute operations, teacher memberships, invitations, and join requests."""

import datetime
import re
import secrets
import string

from app.extensions import db
from app.models import Institute, InstituteTeacher, InstituteInvitation, User
from app.models.institute import InstituteJoinRequest


def _generate_join_code(institute_name: str) -> str:
    """Generate a short unique join code like ANG-4K7M from the institute name."""
    # Extract up to 3 uppercase letters from name
    letters = re.sub(r'[^A-Za-z]', '', institute_name).upper()
    prefix = (letters[:3] if len(letters) >= 3 else letters.ljust(3, 'X'))
    # SEC-C5: use a cryptographic generator and a longer suffix (36^8 options).
    chars = string.ascii_uppercase + string.digits
    suffix = ''.join(secrets.choice(chars) for _ in range(8))
    return f"{prefix}-{suffix}"


def _unique_join_code(institute_name: str) -> str:
    """Generate a join code guaranteed unique in the DB."""
    for _ in range(10):
        code = _generate_join_code(institute_name)
        if not Institute.query.filter_by(join_code=code).first():
            return code
    # Fallback: fully random 8-char code
    chars = string.ascii_uppercase + string.digits
    return ''.join(secrets.choice(chars) for _ in range(12))


class InstituteService:
    @staticmethod
    def create_institute(name: str, admin_user_id: int, address: str | None = None, logo_url: str | None = None) -> Institute:
        """Create a new institute, set up the admin user as coordinator, and assign fields."""
        admin = db.session.get(User, admin_user_id)
        if not admin:
            raise ValueError(f"Admin user with ID {admin_user_id} not found")

        join_code = _unique_join_code(name)

        inst = Institute(
            name=name,
            address=address,
            logo_url=logo_url,
            join_code=join_code,
            admin_user_id=admin_user_id,
            subscription_plan="starter",
            is_active=True,
        )
        db.session.add(inst)
        db.session.flush()  # Populates inst.id

        # Map admin user as coordinator membership
        membership = InstituteTeacher(
            institute_id=inst.id,
            user_id=admin_user_id,
            role="coordinator",
            is_active=True,
        )
        db.session.add(membership)

        # Update User properties
        admin.primary_institute_id = inst.id
        admin.institute_admin_of = inst.id

        db.session.commit()
        return inst

    @staticmethod
    def regenerate_join_code(institute_id: int) -> str:
        """Generate a new join code for an institute (invalidates old one)."""
        inst = db.session.get(Institute, institute_id)
        if not inst:
            raise ValueError(f"Institute {institute_id} not found")
        new_code = _unique_join_code(inst.name)
        inst.join_code = new_code
        db.session.commit()
        return new_code

    @staticmethod
    def create_join_request(join_code: str, user_id: int, message: str | None = None) -> tuple[bool, str, InstituteJoinRequest | None]:
        """
        Submit a join request using an institute code.
        Returns (success, message, request_obj_or_None).
        """
        inst = Institute.query.filter_by(join_code=join_code.strip().upper()).first()
        if not inst:
            return False, "No institute found with that code. Check and try again.", None

        if not inst.is_active:
            return False, "This institute is no longer active.", None

        # Already a member?
        existing_member = InstituteTeacher.query.filter_by(
            institute_id=inst.id, user_id=user_id
        ).first()
        if existing_member:
            return False, "You are already a member of this institute.", None

        # Already has a pending request?
        pending = InstituteJoinRequest.query.filter_by(
            institute_id=inst.id, user_id=user_id, status="pending"
        ).first()
        if pending:
            return False, "You already have a pending request to join this institute.", None

        req = InstituteJoinRequest(
            institute_id=inst.id,
            user_id=user_id,
            message=message or None,
            status="pending",
        )
        db.session.add(req)
        db.session.commit()
        return True, f"Request sent to {inst.name}. You'll be notified once approved.", req

    @staticmethod
    def approve_request(request_id: int, reviewer_id: int) -> tuple[bool, str]:
        """Approve a join request — creates InstituteTeacher membership."""
        req = db.session.get(InstituteJoinRequest, request_id)
        if not req or req.status != "pending":
            return False, "Request not found or already processed."

        # Create membership
        membership = InstituteTeacher(
            institute_id=req.institute_id,
            user_id=req.user_id,
            role="instructor",
            is_active=True,
        )
        db.session.add(membership)

        # Set primary institute if not already set
        user = db.session.get(User, req.user_id)
        if user and user.primary_institute_id is None:
            user.primary_institute_id = req.institute_id

        req.status = "approved"
        req.reviewed_at = datetime.datetime.now(datetime.UTC)
        req.reviewed_by = reviewer_id
        db.session.commit()
        return True, f"{user.display_name or user.username} approved successfully."

    @staticmethod
    def reject_request(request_id: int, reviewer_id: int) -> tuple[bool, str]:
        """Reject a join request."""
        req = db.session.get(InstituteJoinRequest, request_id)
        if not req or req.status != "pending":
            return False, "Request not found or already processed."

        user = db.session.get(User, req.user_id)
        req.status = "rejected"
        req.reviewed_at = datetime.datetime.now(datetime.UTC)
        req.reviewed_by = reviewer_id
        db.session.commit()
        return True, f"Request from {user.display_name or user.username if user else 'teacher'} rejected."

    @staticmethod
    def invite_teacher(institute_id: int, email: str, role: str = "instructor", inviter_id: int | None = None) -> InstituteInvitation:
        """Create a token-based invitation for a teacher to join the institute.

        Inviting the same address again renews the waiting invitation (same
        link, seven more days) instead of adding a second one."""
        email = email.strip().lower()
        expires_at = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=7)

        waiting = InstituteInvitation.query.filter(
            InstituteInvitation.institute_id == institute_id,
            db.func.lower(InstituteInvitation.email) == email,
        ).order_by(InstituteInvitation.id).all()
        if waiting:
            inv = waiting[0]
            inv.expires_at, inv.role, inv.created_by = expires_at, role, inviter_id
            for extra in waiting[1:]:
                db.session.delete(extra)
            db.session.commit()
            return inv
        token = secrets.token_urlsafe(32)

        inv = InstituteInvitation(
            institute_id=institute_id,
            email=email,
            token=token,
            role=role,
            expires_at=expires_at,
            created_by=inviter_id,
        )
        db.session.add(inv)
        db.session.commit()
        return inv

    @staticmethod
    def _may_invite(institute_id: int, user_id: int) -> bool:
        """True for the institute's owner and its present coordinators."""
        institute = db.session.get(Institute, institute_id)
        if institute and institute.admin_user_id == user_id:
            return True
        return InstituteTeacher.query.filter_by(
            institute_id=institute_id, user_id=user_id, role="coordinator", is_active=True
        ).first() is not None

    @staticmethod
    def accept_invitation(token: str, user_id: int) -> tuple[bool, str]:
        """Validate invitation token and link the user to the institute."""
        inv = InstituteInvitation.query.filter_by(token=token).first()
        if not inv:
            return False, "Invitation not found"

        user = db.session.get(User, user_id)
        if not user:
            return False, "User not found"

        if user.role not in ("teacher", "admin"):
            return False, "Only teachers can join an institute."

        if user.username.lower() != inv.email.lower():
            return False, f"This invitation was issued to {inv.email}, not {user.username}."

        now = datetime.datetime.now(datetime.UTC)
        if inv.expires_at.replace(tzinfo=datetime.UTC) < now:
            db.session.delete(inv)
            db.session.commit()
            return False, "Invitation expired"

        if inv.created_by and not InstituteService._may_invite(inv.institute_id, inv.created_by):
            db.session.delete(inv)
            db.session.commit()
            return False, "This invitation is no longer valid. Please ask the institute for a new one."

        # Check if already a member
        existing = InstituteTeacher.query.filter_by(
            institute_id=inv.institute_id, user_id=user_id
        ).first()
        if existing:
            db.session.delete(inv)
            db.session.commit()
            return False, "User is already a member of this institute"

        # Create teacher membership
        membership = InstituteTeacher(
            institute_id=inv.institute_id,
            user_id=user_id,
            role=inv.role or "instructor",
            is_active=True,
        )
        db.session.add(membership)

        # Set user's primary institute if not set
        if user.primary_institute_id is None:
            user.primary_institute_id = inv.institute_id

        # Delete invitation
        db.session.delete(inv)
        db.session.commit()
        return True, "Invitation accepted successfully"

    @staticmethod
    def accept_join_code(join_code: str, user_id: int) -> tuple[bool, str]:
        """Turn a join code into a join REQUEST that the institute admin approves.

        SEC-C5: join codes are printed on posters and shared in groups, so a code
        on its own must never grant membership (which gives read/edit access to
        every student, fee and mark in the institute). Kept under the old name
        so the login, sign-up and verification flows all go through approval.
        """
        if not join_code:
            return False, "Join code is required."
        user = db.session.get(User, user_id)
        if not user:
            return False, "User not found"
        if user.role not in ("teacher", "admin"):
            return False, "Only teachers can join an institute."
        ok, msg, _req = InstituteService.create_join_request(join_code, user_id)
        if ok:
            return True, "Request sent. The institute admin will review it."
        return False, msg

    @staticmethod
    def _split_records(institute, user_id: int) -> None:
        """Part a leaving teacher's classes from the institute's.

        The institute's classes go to its admin. The teacher's private classes
        stay theirs, and the rows below them lose the institute's stamp.
        """
        from app.models import (
            Attendance, Batch, CourseClass, Exam, FeeLedger, Homework, ParentInteraction, Score,
            StudentProfile,
        )
        theirs = [r.id for r in db.session.query(CourseClass.id).filter_by(
            institute_id=institute.id, user_id=user_id)]
        children = StudentProfile.query.join(Batch, StudentProfile.batch_id == Batch.id).filter(
            Batch.course_class_id.in_(theirs)).all()
        for child in children:  # the leaving teacher knows these links and codes
            child.renew_family_access()
        ParentInteraction.query.filter(
            ParentInteraction.teacher_id == user_id,
            ParentInteraction.student_id.in_([c.id for c in children]),
        ).update({"teacher_id": institute.admin_user_id}, synchronize_session=False)
        CourseClass.query.filter(CourseClass.id.in_(theirs)).update(
            {"user_id": institute.admin_user_id}, synchronize_session=False)

        courses = [r.id for r in db.session.query(CourseClass.id).filter_by(
            user_id=user_id, institute_id=None)]
        batches = [r.id for r in db.session.query(Batch.id).filter(Batch.course_class_id.in_(courses))]
        students = [r.id for r in db.session.query(StudentProfile.id).filter(
            StudentProfile.batch_id.in_(batches))]
        for model, column, ids in (
            (Batch, Batch.id, batches),
            (StudentProfile, StudentProfile.id, students),
            (Exam, Exam.batch_id, batches),
            (Homework, Homework.batch_id, batches),
            (Score, Score.student_id, students),
            (Attendance, Attendance.student_id, students),
            (FeeLedger, FeeLedger.class_id, courses),
        ):
            model.query.filter(column.in_(ids), model.institute_id == institute.id).update(
                {"institute_id": None}, synchronize_session=False)

    @staticmethod
    def remove_teacher(institute_id: int, user_id: int) -> bool:
        """Remove a teacher from the institute and update their user record."""
        membership = InstituteTeacher.query.filter_by(
            institute_id=institute_id, user_id=user_id
        ).first()
        if not membership:
            return False

        db.session.delete(membership)
        InstituteService._split_records(membership.institute, user_id)

        user = db.session.get(User, user_id)
        # Invitations they sent, or still hold, end with the membership.
        InstituteInvitation.query.filter(
            InstituteInvitation.institute_id == institute_id,
            db.or_(
                InstituteInvitation.created_by == user_id,
                db.func.lower(InstituteInvitation.email) == (user.username if user else "").lower(),
            ),
        ).delete(synchronize_session=False)
        if user:
            if user.primary_institute_id == institute_id:
                other_membership = InstituteTeacher.query.filter(
                    InstituteTeacher.institute_id != institute_id,
                    InstituteTeacher.user_id == user_id,
                    InstituteTeacher.is_active
                ).first()
                user.primary_institute_id = other_membership.institute_id if other_membership else None

            if user.institute_admin_of == institute_id:
                user.institute_admin_of = None

        db.session.commit()
        db.session.expire_all()
        return True
