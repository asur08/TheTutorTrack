"""Service to handle Institute operations, teacher memberships, invitations, and join requests."""

import datetime
import re
import secrets

from app.extensions import db
from app.models import Institute, InstituteTeacher, InstituteInvitation, User
from app.models.institute import InstituteJoinRequest


# No 0/O or 1/I so codes can be read aloud and typed without mistakes.
_JOIN_CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_JOIN_CODE_RANDOM_LEN = 8  # 32**8 ≈ 1 trillion combinations


def _random_code_chars(length: int) -> str:
    return ''.join(secrets.choice(_JOIN_CODE_CHARS) for _ in range(length))


def _generate_join_code(institute_name: str) -> str:
    """Generate a join code like ANG-K7M4Q2XP: a readable name prefix + 8 secure random chars.

    The prefix comes from the public institute name, so all of the secrecy is in
    the random part.
    """
    letters = re.sub(r'[^A-Za-z]', '', institute_name).upper()
    prefix = (letters[:3] if len(letters) >= 3 else letters.ljust(3, 'X'))
    return f"{prefix}-{_random_code_chars(_JOIN_CODE_RANDOM_LEN)}"


def _unique_join_code(institute_name: str) -> str:
    """Generate a join code guaranteed unique in the DB."""
    for _ in range(10):
        code = _generate_join_code(institute_name)
        if not Institute.query.filter_by(join_code=code).first():
            return code
    # Fallback: fully random code
    return _random_code_chars(_JOIN_CODE_RANDOM_LEN + 4)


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
        user = db.session.get(User, user_id)
        if not user or user.role not in ("teacher", "admin"):
            return False, "Only teachers can join an institute.", None

        inst = Institute.query.filter_by(join_code=(join_code or "").strip().upper()).first()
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
        """Create a token-based invitation for a teacher to join the institute."""
        token = secrets.token_urlsafe(32)
        expires_at = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=7)

        inv = InstituteInvitation(
            institute_id=institute_id,
            email=email.strip().lower(),
            token=token,
            role=role,
            expires_at=expires_at,
            created_by=inviter_id,
        )
        db.session.add(inv)
        db.session.commit()
        return inv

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
    def remove_teacher(institute_id: int, user_id: int) -> bool:
        """Remove a teacher from the institute and update their user record."""
        membership = InstituteTeacher.query.filter_by(
            institute_id=institute_id, user_id=user_id
        ).first()
        if not membership:
            return False

        db.session.delete(membership)

        user = db.session.get(User, user_id)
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
        return True
