"""User Verification and Registration Orchestration Service."""

import re

class UserVerificationService:
    GENERIC_DOMAINS = frozenset({
        "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com",
        "icloud.com", "zoho.com", "protonmail.com", "mail.com", "gmx.com",
        "yandex.com"
    })

    TRUSTED_PARTNER_DOMAINS = frozenset({
        "ncert.nic.in", "cbse.gov.in", "kvsangathan.nic.in", "davuniversity.org",
        "angle-tuition.com", "thetutortrack.com"
    })

    @classmethod
    def evaluate_registration(cls, payload: dict) -> dict:
        """Processes new teacher registrations, evaluates risks, and assigns account status."""
        user_id = payload.get("user_id")
        email = payload.get("email", "").strip().lower()
        email_verified = bool(payload.get("email_verified", False))
        phone_number = payload.get("phone_number", "").strip()
        name = payload.get("name", "").strip()
        payload.get("coaching_name", "").strip()
        signup_source = payload.get("signup_source", "Email/Password")

        # Parse domain
        domain = ""
        if "@" in email:
            domain = email.split("@")[-1]

        # Evaluation flags
        is_generic = domain in cls.GENERIC_DOMAINS or not domain
        is_trusted_partner = domain in cls.TRUSTED_PARTNER_DOMAINS
        is_custom_domain = not is_generic and not is_trusted_partner
        is_google_oauth = signup_source == "Google OAuth"

        # Determine status, risk, reasoning
        assigned_status = "Sandbox"
        risk_assessment = "Low"
        reasoning = ""
        admin_action_required = False

        if not email or not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            # Malicious / Fake email format
            assigned_status = "Sandbox"
            risk_assessment = "High"
            reasoning = "Invalid or malicious email format."
            admin_action_required = True
        elif not name or not phone_number:
            # Incomplete profile data
            assigned_status = "Sandbox"
            risk_assessment = "Medium"
            reasoning = "Incomplete profile data (missing name or phone number)."
            admin_action_required = False
        elif not email_verified:
            # Email not verified
            assigned_status = "Sandbox"
            risk_assessment = "High"
            reasoning = "Email address has not been verified."
            admin_action_required = True
        elif is_trusted_partner:
            # Known / Trusted institution domain
            assigned_status = "Verified"
            risk_assessment = "Low"
            reasoning = f"Email belongs to a trusted partner/institution domain: {domain}."
            admin_action_required = False
        elif is_google_oauth and is_custom_domain:
            # Custom verified domain via Google OAuth
            assigned_status = "Verified"
            risk_assessment = "Low"
            reasoning = f"Verified custom domain ({domain}) signed up via Google OAuth."
            admin_action_required = False
        elif is_generic:
            # Generic domain even if verified
            assigned_status = "Sandbox"
            risk_assessment = "Low" if is_google_oauth else "Medium"
            reasoning = f"Organic signup using a generic email provider ({domain})."
            admin_action_required = False
        else:
            # Other custom domains (non-Google OAuth, not pre-approved)
            assigned_status = "Sandbox"
            risk_assessment = "Medium"
            reasoning = f"Custom domain signup ({domain}) via standard email/password."
            admin_action_required = True

        # Build notification message
        if assigned_status == "Verified":
            admin_notification_message = (
                f"Trusted teacher {name} ({email}) registered successfully - account set to Verified."
            )
        else:
            admin_notification_message = (
                f"Organic user {name} ({email}) signed up via {signup_source} - placed in Sandbox mode."
            )

        return {
            "user_id": user_id,
            "assigned_status": assigned_status,
            "risk_assessment": risk_assessment,
            "reasoning": reasoning,
            "admin_action_required": admin_action_required,
            "admin_notification_message": admin_notification_message
        }
