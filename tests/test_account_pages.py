"""Tests for the account page, "List a home" and changing the phone number."""

import re

from sqlalchemy import select

from app.extensions import db
from app.models import User
from app.services import auth_service, listing_service
from app.web import rate_limits
from tests.helpers import GOOD_PASSWORD, create_user, csrf_token_from, log_in, page, post_form

OWNER_EMAIL = "owner@example.com"


def make_owner(phone="+919876543210"):
    owner = auth_service.register_user("Olive Owner", OWNER_EMAIL, GOOD_PASSWORD, role="owner")
    owner.whatsapp_e164 = phone
    db.session.commit()
    return owner


def stored(email):
    db.session.expire_all()
    return db.session.scalar(select(User).where(User.email == email))


def visible_fields(html):
    ids = []
    for tag in re.findall(r"<(?:input|select|textarea)\b[^>]*>", html):
        kind = re.search(r'\btype="([^"]+)"', tag)
        if kind and kind.group(1) in ("hidden", "submit", "button"):
            continue
        identifier = re.search(r'\bid="([^"]+)"', tag)
        ids.append(identifier.group(1) if identifier else None)
    return ids


# ------------------------------------------------------------------ the account page

def test_the_account_page_needs_a_login(client):
    response = client.get("/account")

    assert response.status_code == 302
    assert response.headers["Location"].startswith("/auth/login")


def test_a_seeker_sees_their_details_and_the_list_a_home_offer(client):
    create_user()
    log_in(client)

    html = page(client, "/account")

    assert "Ada Lovelace" in html
    assert "ada@example.com" in html
    assert "Looking for a home" in html
    assert "Have a home to rent out?" in html
    assert 'href="/become-owner"' in html
    assert "Change phone number" not in html


def test_an_owner_sees_their_phone_number_and_the_change_form(client):
    make_owner()
    log_in(client, email=OWNER_EMAIL)

    html = page(client, "/account")

    assert "+91 98765 43210" in html
    assert 'action="/account/phone"' in html
    assert "Owner" in html
    assert "Have a home to rent out?" not in html


# --------------------------------------------------------------------- List a home

def test_the_list_a_home_page_needs_a_login(client):
    response = client.get("/become-owner")

    assert response.status_code == 302
    assert response.headers["Location"].startswith("/auth/login")


def test_the_list_a_home_page_asks_for_a_phone_number_and_agreement(client):
    create_user()
    log_in(client)

    html = page(client, "/become-owner")

    assert 'type="tel"' in html
    assert 'name="phone"' in html
    assert 'name="consent"' in html
    assert 'name="csrf_token"' in html


def test_a_seeker_becomes_an_owner(client):
    user = create_user()
    log_in(client)

    response = post_form(client, "/become-owner", {"phone": "98765 43210", "consent": "yes"})

    assert response.status_code == 302
    assert response.headers["Location"] == "/account"
    assert "You can now list homes" in page(client, "/account")
    owner = stored("ada@example.com")
    assert owner.role == "owner"
    assert owner.whatsapp_e164 == "+919876543210"
    assert listing_service.create_draft(owner, {"title": "My first listing here"}).owner_id == user.id


def test_the_agreement_box_must_be_ticked(client):
    create_user()
    log_in(client)

    response = post_form(client, "/become-owner", {"phone": "98765 43210"})

    assert response.status_code == 400
    assert "Please tick the box" in response.get_data(as_text=True)
    assert stored("ada@example.com").role == "seeker"


def test_a_bad_phone_number_is_refused_and_what_was_typed_is_kept(client):
    create_user()
    log_in(client)

    wrong = post_form(client, "/become-owner", {"phone": "12345", "consent": "yes"})
    blank = post_form(client, "/become-owner", {"phone": "", "consent": "yes"})

    assert wrong.status_code == 400
    assert "10-digit Indian mobile number" in wrong.get_data(as_text=True)
    assert 'value="12345"' in wrong.get_data(as_text=True)
    assert blank.status_code == 400
    assert "Please enter your phone number" in blank.get_data(as_text=True)
    assert stored("ada@example.com").role == "seeker"


def test_every_problem_is_shown_at_once(client):
    create_user()
    log_in(client)

    html = post_form(client, "/become-owner", {"phone": "12345"}).get_data(as_text=True)

    assert "Please tick the box" in html
    assert "10-digit Indian mobile number" in html


def test_admins_cannot_list_homes_and_owners_are_sent_to_their_account(client, app):
    auth_service.create_admin("Site Admin", "admin@example.com", GOOD_PASSWORD)
    log_in(client, email="admin@example.com")
    assert client.get("/become-owner").status_code == 403

    other = app.test_client()
    make_owner()
    log_in(other, email=OWNER_EMAIL)
    response = other.get("/become-owner")
    assert response.status_code == 302
    assert response.headers["Location"] == "/account"


# --------------------------------------------------------------- changing the number

def test_an_owner_can_change_the_phone_number(client):
    make_owner()
    log_in(client, email=OWNER_EMAIL)

    response = post_form(
        client, "/account/phone", {"phone": "+44 7911 123456", "password": GOOD_PASSWORD}, form_page="/account"
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/account"
    assert "was updated" in page(client, "/account")
    assert stored(OWNER_EMAIL).whatsapp_e164 == "+447911123456"


def test_a_wrong_password_does_not_change_the_number_and_is_never_shown_again(client):
    make_owner()
    log_in(client, email=OWNER_EMAIL)

    response = post_form(
        client, "/account/phone", {"phone": "98765 43211", "password": "typed-wrong-password-1"}, form_page="/account"
    )
    html = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "That password is not correct" in html
    assert 'value="98765 43211"' in html
    assert "typed-wrong-password-1" not in html
    assert stored(OWNER_EMAIL).whatsapp_e164 == "+919876543210"


def test_an_invalid_new_number_is_refused(client):
    make_owner()
    log_in(client, email=OWNER_EMAIL)

    response = post_form(
        client, "/account/phone", {"phone": "12345", "password": GOOD_PASSWORD}, form_page="/account"
    )

    assert response.status_code == 400
    assert "10-digit Indian mobile number" in response.get_data(as_text=True)
    assert stored(OWNER_EMAIL).whatsapp_e164 == "+919876543210"


def test_only_owners_can_use_the_change_phone_form(client, app):
    create_user()
    log_in(client)
    token = csrf_token_from(client, "/account")
    seeker = client.post(
        "/account/phone", data={"phone": "98765 43210", "password": GOOD_PASSWORD, "csrf_token": token}
    )
    assert seeker.status_code == 403

    visitor = app.test_client()
    visitor_token = csrf_token_from(visitor, "/auth/login")
    anonymous = visitor.post("/account/phone", data={"phone": "98765 43210", "csrf_token": visitor_token})
    assert anonymous.status_code == 302
    assert anonymous.headers["Location"].startswith("/auth/login")


def test_changing_the_number_needs_a_csrf_token(client):
    make_owner()
    log_in(client, email=OWNER_EMAIL)

    response = client.post("/account/phone", data={"phone": "98765 43211", "password": GOOD_PASSWORD})

    assert response.status_code == 400
    assert stored(OWNER_EMAIL).whatsapp_e164 == "+919876543210"


def test_repeated_wrong_passwords_are_stopped(client):
    make_owner()
    log_in(client, email=OWNER_EMAIL)
    limit = int(rate_limits.CHANGE_PHONE_PER_USER.split()[0])

    for _ in range(limit):
        wrong = post_form(
            client, "/account/phone", {"phone": "98765 43211", "password": "wrong-password-1"}, form_page="/account"
        )
        assert wrong.status_code == 400

    blocked = post_form(
        client, "/account/phone", {"phone": "98765 43211", "password": GOOD_PASSWORD}, form_page="/account"
    )
    assert blocked.status_code == 429
    assert stored(OWNER_EMAIL).whatsapp_e164 == "+919876543210"


# ------------------------------------------------------------------ links and design

def test_the_register_page_can_preselect_the_owner_choice(client):
    owner_choice = page(client, "/auth/register?role=owner")
    default_choice = page(client, "/auth/register")
    junk_choice = page(client, "/auth/register?role=admin")

    assert 'value="owner" checked' in owner_choice
    assert 'value="seeker" checked' not in owner_choice
    assert 'value="seeker" checked' in default_choice
    assert 'value="seeker" checked' in junk_choice
    assert 'value="admin"' not in junk_choice


def test_the_menu_offers_list_a_home_to_the_right_people(client, app):
    assert 'href="/auth/register?role=owner"' in page(client, "/")

    create_user()
    log_in(client)
    assert 'href="/become-owner"' in page(client, "/")

    owner_browser = app.test_client()
    make_owner()
    log_in(owner_browser, email=OWNER_EMAIL)
    owner_home = page(owner_browser, "/")
    assert "List a home" not in owner_home
    assert 'href="/account"' in owner_home


def test_the_account_pages_have_labelled_fields_and_no_inline_styles(client, app):
    create_user()
    log_in(client)
    seeker_pages = [page(client, "/account"), page(client, "/become-owner")]

    owner_browser = app.test_client()
    make_owner()
    log_in(owner_browser, email=OWNER_EMAIL)
    owner_page = page(owner_browser, "/account")

    for html in seeker_pages + [owner_page]:
        for identifier in visible_fields(html):
            assert identifier is not None
            assert f'for="{identifier}"' in html, identifier
        assert ' style="' not in html
        assert re.search(r"<script(?![^>]*\bsrc=)", html) is None
    assert 'class="auth-card card"' in seeker_pages[1]



def test_an_indian_number_with_a_wrong_first_digit_gets_a_specific_message(client):
    create_user()
    log_in(client)

    html = post_form(client, "/become-owner", {"phone": "5876543210", "consent": "yes"}).get_data(as_text=True)

    assert "start with 6, 7, 8 or 9" in html
    assert stored("ada@example.com").role == "seeker"