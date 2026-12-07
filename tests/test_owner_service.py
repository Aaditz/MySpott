"""Tests for becoming an owner and changing the phone number (real PostgreSQL test database)."""

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import User
from app.services import auth_service, listing_service, owner_service
from app.services.owner_service import OnboardingError
from app.services.validation import ValidationError
from tests.helpers import GOOD_PASSWORD, create_user


def make_owner(phone="+919876543210"):
    owner = auth_service.register_user("Olive Owner", "owner@example.com", GOOD_PASSWORD, role="owner")
    owner.whatsapp_e164 = phone
    db.session.commit()
    return owner


def saved(email):
    db.session.expire_all()
    return db.session.scalar(select(User).where(User.email == email))


def test_a_seeker_becomes_an_owner_with_a_normalised_phone_number(app):
    user = create_user()

    owner_service.become_owner(user, "98765 43210")

    stored = saved("ada@example.com")
    assert stored.role == "owner"
    assert stored.whatsapp_e164 == "+919876543210"


def test_a_new_owner_can_start_a_listing(app):
    user = create_user()
    owner_service.become_owner(user, "98765 43210")

    listing = listing_service.create_draft(user, {"title": "My first listing here"})

    assert listing.owner_id == user.id


def test_a_bad_or_missing_phone_number_changes_nothing(app):
    user = create_user()

    for bad in ["12345", "", None, "abc"]:
        with pytest.raises(ValidationError) as error:
            owner_service.become_owner(user, bad)
        assert "phone" in error.value.errors, repr(bad)

    stored = saved("ada@example.com")
    assert stored.role == "seeker"
    assert stored.whatsapp_e164 is None


def test_admins_and_owners_cannot_become_owners(app):
    admin = auth_service.create_admin("Site Admin", "admin@example.com", GOOD_PASSWORD)
    owner = make_owner()

    with pytest.raises(OnboardingError):
        owner_service.become_owner(admin, "98765 43210")
    with pytest.raises(OnboardingError):
        owner_service.become_owner(owner, "98765 43211")
    assert saved("admin@example.com").role == "admin"
    assert saved("owner@example.com").whatsapp_e164 == "+919876543210"


def test_an_owner_can_change_the_phone_number_with_the_right_password(app):
    owner = make_owner()

    owner_service.change_phone(owner, "+44 7911 123456", GOOD_PASSWORD)

    assert saved("owner@example.com").whatsapp_e164 == "+447911123456"


def test_a_wrong_or_missing_password_leaves_the_phone_number_alone(app):
    owner = make_owner()

    for password in ["not-the-password-1", "", None]:
        with pytest.raises(ValidationError) as error:
            owner_service.change_phone(owner, "98765 43211", password)
        assert "password" in error.value.errors, repr(password)

    assert saved("owner@example.com").whatsapp_e164 == "+919876543210"


def test_an_invalid_or_blank_new_number_is_refused(app):
    owner = make_owner()

    for bad in ["12345", "", None]:
        with pytest.raises(ValidationError) as error:
            owner_service.change_phone(owner, bad, GOOD_PASSWORD)
        assert "phone" in error.value.errors, repr(bad)

    assert saved("owner@example.com").whatsapp_e164 == "+919876543210"


def test_only_owners_have_a_phone_number_to_change(app):
    seeker = create_user()

    with pytest.raises(OnboardingError):
        owner_service.change_phone(seeker, "98765 43210", GOOD_PASSWORD)