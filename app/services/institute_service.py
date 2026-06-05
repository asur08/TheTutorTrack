"""Service to handle Institute operations, teacher memberships, and invitations."""

import datetime
import secrets
from app.extensions import db
from app.models import Institute, InstituteTeacher, InstituteInvitation, User


class InstituteService:
    @staticmethod
    def create_institute(name: str, admin_user_id: int, address: str | None = None, logo_url: str | None = None) -> Institute:
        """Create a new institute, set up the admin user as coordinator, and assign fields."""
        admin = db.session.get(User, admin_user_id)
        if not admin:
            raise ValueError(f"Admin user with ID {admin_user_id} not found")

        inst = Institute(
            name=name,
            address=address,
            logo_url=logo_url,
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
        user = db.session.get(User, user_id)
        if user and user.primary_institute_id is None:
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
            # If primary institute is the removed one, clear it or swap to another membership
            if user.primary_institute_id == institute_id:
                other_membership = InstituteTeacher.query.filter(
                    InstituteTeacher.institute_id != institute_id,
                    InstituteTeacher.user_id == user_id,
                    InstituteTeacher.is_active == True
                ).first()
                user.primary_institute_id = other_membership.institute_id if other_membership else None

            # If user was the admin/coordinator of the institute, clear that too
            if user.institute_admin_of == institute_id:
                user.institute_admin_of = None

        db.session.commit()
        return True
