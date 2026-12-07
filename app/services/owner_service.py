"""Becoming an owner and managing the owner's phone number."""

from app.extensions import db
from app.models import User
from app.services.phone import normalise_phone
from app.services.validation import ValidationError


class OnboardingError(Exception):
    """The request makes no sense for this account. The message is safe to show."""

    def __init__(self, message):
        self.message = message
        super().__init__(message)


def _valid_phone(raw_phone):
    phone, error = normalise_phone(raw_phone)
    if error:
        raise ValidationError({"phone": error})
    if phone is None:
        raise ValidationError({"phone": "Please enter your phone number."})
    return phone


def become_owner(user, raw_phone):
    """Switch a seeker to an owner, saving the phone number people will use to reach them."""
    if user.role == User.ROLE_ADMIN:
        raise OnboardingError("Administrators cannot list homes.")
    if user.role == User.ROLE_OWNER:
        raise OnboardingError("You are already an owner.")

    phone = _valid_phone(raw_phone)
    user.role = User.ROLE_OWNER
    user.whatsapp_e164 = phone
    db.session.commit()
    return user


def change_phone(user, raw_phone, password):
    """Change an owner's phone number. The account password is needed, so that someone who
    finds a logged-in browser cannot quietly send every enquiry to their own phone."""
    if user.role != User.ROLE_OWNER:
        raise OnboardingError("Only owners have a phone number to change.")
    if not isinstance(password, str) or not password or not user.check_password(password):
        raise ValidationError({"password": "That password is not correct."})

    user.whatsapp_e164 = _valid_phone(raw_phone)
    db.session.commit()
    return user