"""Tests that walk through an owner's journey, the way they would in a browser."""

import re
from datetime import date, timedelta

from app.extensions import db
from app.models import Property, User
from app.models.user import utc_now
from app.services import auth_service, email_service
from tests.helpers import (
    GOOD_PASSWORD,
    log_in,
    page,
    post_form,
    register_via_page,
    verification_path_from,
)


def complete_form(**overrides):
    values = {
        "title": "Spacious 1BHK near the metro",
        "property_type": "1BHK",
        "monthly_rent": "18,500",
        "security_deposit": "55,500",
        "electricity_bill": "separate",
        "water_bill": "included",
        "address_line": "Flat 4B, Lotus Residency",
        "locality": "Kothanur",
        "city": "Bengaluru",
        "postal_code": "560077",
        "description": "A bright, well-ventilated flat close to shops and public transport.",
        "available_from": (date.today() + timedelta(days=14)).isoformat(),
    }
    values.update(overrides)
    return values


def stored_user(email):
    db.session.expire_all()
    return db.session.scalar(db.select(User).where(User.email == email))


def stored_listing(listing_id):
    db.session.expire_all()
    return db.session.get(Property, listing_id)


def act(client, listing_id, action):
    return post_form(client, f"/owner/listings/{listing_id}/{action}", {}, form_page="/owner/listings")


def test_an_owner_can_sign_up_confirm_add_a_phone_number_list_a_home_and_manage_it(app, client):
    email_service.outbox.clear()

    # 1. "List a home" in the menu opens the sign-up page with the owner choice selected.
    assert 'value="owner" checked' in page(client, "/auth/register?role=owner")
    register_via_page(client, name="Priya Nair", email="priya@example.com", role="owner")
    owner = stored_user("priya@example.com")
    assert owner.role == "owner"
    assert owner.whatsapp_e164 is None
    assert "My listings" in page(client, "/")

    # 2. The first draft is saved. The dashboard reminds about the missing phone number.
    response = post_form(client, "/owner/listings/new", complete_form())
    listing_id = int(re.fullmatch(r"/owner/listings/(\d+)/edit", response.headers["Location"]).group(1))
    html = page(client, "/owner/listings")
    assert "Spacious 1BHK near the metro" in html
    assert "Add your phone number" in html

    # 3. Publishing is refused: the email is not confirmed and there is no phone number yet.
    act(client, listing_id, "publish")
    html = page(client, "/owner/listings")
    assert "confirm your email address before publishing" in html
    assert "phone number" in html
    assert ">Draft<" in html

    # 4. The email address is confirmed with the link from the welcome email.
    post_form(client, verification_path_from(email_service.outbox[0]), {})
    assert stored_user("priya@example.com").is_email_verified is True

    # 5. The phone number is added on the account page (the password is asked for).
    post_form(
        client, "/account/phone", {"phone": "98765 43210", "password": GOOD_PASSWORD}, form_page="/account"
    )
    assert stored_user("priya@example.com").whatsapp_e164 == "+919876543210"
    assert "Add your phone number" not in page(client, "/owner/listings")

    # 6. Now the listing can go live.
    act(client, listing_id, "publish")
    html = page(client, "/owner/listings")
    assert "Your listing is live" in html
    assert ">Live<" in html
    assert "Expires in 60 days" in html

    # 7. Pause, resume, mark as rented, relist.
    for action, badge in (("pause", ">Paused<"), ("resume", ">Live<"), ("rented", ">Rented<"), ("resume", ">Live<")):
        act(client, listing_id, action)
        assert badge in page(client, "/owner/listings"), action

    # 8. Removing hides it from the dashboard but keeps the record.
    act(client, listing_id, "remove")
    assert "Spacious 1BHK near the metro" not in page(client, "/owner/listings")
    assert stored_listing(listing_id).status == "removed"


def test_an_owner_without_a_phone_number_is_reminded_on_the_dashboard(client):
    owner = auth_service.register_user("Olive Owner", "owner@example.com", GOOD_PASSWORD, role="owner")
    owner.email_verified_at = utc_now()
    db.session.commit()
    log_in(client, email="owner@example.com")

    reminder = page(client, "/owner/listings")
    assert "Add your phone number" in reminder
    assert 'href="/account"' in reminder

    owner.whatsapp_e164 = "+919876543210"
    db.session.commit()
    assert "Add your phone number" not in page(client, "/owner/listings")