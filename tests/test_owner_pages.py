"""Tests for the owner's pages: dashboard, listing form and the action buttons."""

import re
from datetime import date, timedelta

from app.extensions import db
from app.models import Property
from app.models.user import utc_now
from app.services import auth_service, listing_service
from app.web import rate_limits
from tests.helpers import GOOD_PASSWORD, create_user, log_in, page, post_form

OWNER_EMAIL = "owner@example.com"
PHONE = "+919876543210"


def make_owner(email=OWNER_EMAIL, verified=True):
    owner = auth_service.register_user("Olive Owner", email, GOOD_PASSWORD, role="owner")
    owner.whatsapp_e164 = PHONE
    if verified:
        owner.email_verified_at = utc_now()
    db.session.commit()
    return owner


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


def owner_with_login(client, verified=True):
    owner = make_owner(verified=verified)
    log_in(client, email=OWNER_EMAIL)
    return owner


def draft_for(owner, **overrides):
    return listing_service.create_draft(owner, complete_form(**overrides))


def stored_listing(listing_id):
    db.session.expire_all()
    return db.session.get(Property, listing_id)


def dashboard(client):
    return page(client, "/owner/listings")


def act(client, listing_id, action):
    return post_form(client, f"/owner/listings/{listing_id}/{action}", {}, form_page="/owner/listings")


def visible_fields(html):
    ids = []
    for tag in re.findall(r"<(?:input|select|textarea)\b[^>]*>", html):
        kind = re.search(r'\btype="([^"]+)"', tag)
        if kind and kind.group(1) in ("hidden", "submit", "button"):
            continue
        identifier = re.search(r'\bid="([^"]+)"', tag)
        ids.append(identifier.group(1) if identifier else None)
    return ids


# --------------------------------------------------------------------- dashboard

def test_the_dashboard_is_for_owners_only(client):
    anonymous = client.get("/owner/listings")
    assert anonymous.status_code == 302
    assert anonymous.headers["Location"].startswith("/auth/login")

    create_user()
    log_in(client)
    assert client.get("/owner/listings").status_code == 403


def test_an_owner_without_listings_sees_an_invitation(client):
    owner_with_login(client)

    html = dashboard(client)

    assert "No listings yet" in html
    assert 'href="/owner/listings/new"' in html
    assert "0 of 10 listings live" in html


def test_the_menu_has_my_listings_for_owners_only(client, app):
    owner_with_login(client)
    assert 'href="/owner/listings"' in page(client, "/")

    seeker_browser = app.test_client()
    create_user()
    log_in(seeker_browser)
    assert "My listings" not in page(seeker_browser, "/")


def test_the_dashboard_shows_only_your_own_listings(client, app):
    owner = owner_with_login(client)
    other = make_owner("other@example.com")
    draft_for(owner, title="My own lovely listing")
    draft_for(other, title="Somebody else's listing")

    html = dashboard(client)

    assert "My own lovely listing" in html
    assert "Somebody else" not in html


def test_money_is_shown_with_indian_digit_grouping(client):
    owner = owner_with_login(client)
    draft_for(owner, monthly_rent="1,25,000")

    assert "₹1,25,000 / month" in dashboard(client)


# --------------------------------------------------------------------- the form

def test_the_new_listing_form_has_every_field_with_a_label(client):
    owner_with_login(client)

    html = page(client, "/owner/listings/new")

    for name in [
        "title", "property_type", "kitchen_available", "kitchen_type", "monthly_rent",
        "security_deposit", "maintenance_charge", "electricity_bill", "water_bill",
        "floor_number", "total_floors", "area_sqft", "available_from", "description",
        "address_line", "locality", "city", "postal_code",
    ]:
        assert f'name="{name}"' in html, name
    for identifier in visible_fields(html):
        assert identifier is not None
        assert f'for="{identifier}"' in html, identifier
    assert 'name="csrf_token"' in html
    assert "Save draft" in html
    assert "js/listing-form.js" in html
    assert 'data-show-when="property_type=1RK"' in html


def test_a_complete_form_saves_a_draft_and_opens_it(client):
    owner_with_login(client)

    response = post_form(client, "/owner/listings/new", complete_form())

    assert response.status_code == 302
    match = re.fullmatch(r"/owner/listings/(\d+)/edit", response.headers["Location"])
    assert match, response.headers["Location"]
    listing = stored_listing(int(match.group(1)))
    assert listing.status == "draft"
    assert listing.monthly_rent == 18500
    html = dashboard(client)
    assert "Draft saved" in html
    assert "Spacious 1BHK near the metro" in html
    assert ">Draft<" in html
    assert "₹18,500 / month" in html
    assert "1 BHK" in html


def test_only_a_title_is_needed_for_a_draft(client):
    owner_with_login(client)

    response = post_form(client, "/owner/listings/new", {"title": "A half written listing"})

    assert response.status_code == 302
    assert "A half written listing" in dashboard(client)


def test_a_form_without_a_title_is_refused_and_nothing_is_saved(client):
    owner_with_login(client)

    response = post_form(client, "/owner/listings/new", {"monthly_rent": "15000"})
    html = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "Please give your listing a title" in html
    assert 'id="title-error"' in html
    assert 'value="15000"' in html
    assert db.session.scalar(db.select(db.func.count(Property.id))) == 0


def test_wrong_values_show_errors_next_to_their_fields_and_keep_what_was_typed(client):
    owner_with_login(client)

    response = post_form(client, "/owner/listings/new", complete_form(monthly_rent="cheap", postal_code="1"))
    html = response.get_data(as_text=True)

    assert response.status_code == 400
    assert 'id="monthly_rent-error"' in html
    assert 'id="postal_code-error"' in html
    assert 'aria-describedby="postal_code-error"' in html
    assert 'value="cheap"' in html
    assert 'role="alert"' in html
    assert db.session.scalar(db.select(db.func.count(Property.id))) == 0


def test_the_edit_page_shows_the_saved_values(client):
    owner = owner_with_login(client)
    listing = draft_for(owner)

    html = page(client, f"/owner/listings/{listing.id}/edit")

    assert "Edit listing" in html
    assert 'value="18500"' in html
    assert 'value="560077"' in html
    assert 'value="1BHK" selected' in html
    assert f'value="{(date.today() + timedelta(days=14)).isoformat()}"' in html
    assert "bright, well-ventilated flat" in html
    assert "Save changes" in html


def test_saving_changes_updates_the_listing(client):
    owner = owner_with_login(client)
    listing = draft_for(owner)
    path = f"/owner/listings/{listing.id}/edit"

    response = post_form(client, path, complete_form(monthly_rent="19,000", title="Spacious 1BHK, now cheaper"))

    assert response.status_code == 302
    assert response.headers["Location"] == path
    assert "Your changes are saved" in page(client, path)
    assert stored_listing(listing.id).monthly_rent == 19000
    assert stored_listing(listing.id).title == "Spacious 1BHK, now cheaper"


def test_the_edit_page_says_what_is_missing_or_offers_to_publish(client):
    owner = owner_with_login(client)
    incomplete = listing_service.create_draft(owner, {"title": "Only a title so far"})
    complete = draft_for(owner)

    missing_html = page(client, f"/owner/listings/{incomplete.id}/edit")
    ready_html = page(client, f"/owner/listings/{complete.id}/edit")

    assert "Before this listing can go live" in missing_html
    assert "monthly rent" in missing_html
    assert "Publish this listing" not in missing_html
    assert "Everything needed is in place" in ready_html
    assert f'action="/owner/listings/{complete.id}/publish"' in ready_html

    listing_service.publish(owner, complete.id)
    live_html = page(client, f"/owner/listings/{complete.id}/edit")
    assert "This listing is live" in live_html
    assert "Publish this listing" not in live_html


def test_nobody_can_open_or_change_someone_elses_listing(client, app):
    owner = make_owner()
    listing = draft_for(owner)
    make_owner("other@example.com")
    other_browser = app.test_client()
    log_in(other_browser, email="other@example.com")

    assert other_browser.get(f"/owner/listings/{listing.id}/edit").status_code == 404
    assert other_browser.get("/owner/listings/999999/edit").status_code == 404
    edit = post_form(
        other_browser, f"/owner/listings/{listing.id}/edit", complete_form(monthly_rent="1,000"),
        form_page="/owner/listings",
    )
    assert edit.status_code == 404
    for action in ("publish", "remove"):
        assert act(other_browser, listing.id, action).status_code == 404
    assert stored_listing(listing.id).monthly_rent == 18500
    assert stored_listing(listing.id).status == "draft"


# ------------------------------------------------------------------- the buttons

def test_a_complete_draft_can_be_published_from_the_dashboard(client):
    owner = owner_with_login(client)
    listing = draft_for(owner)

    response = act(client, listing.id, "publish")

    assert response.status_code == 302
    assert response.headers["Location"] == "/owner/listings"
    html = dashboard(client)
    assert "Your listing is live" in html
    assert ">Live<" in html
    assert "Expires in 60 days" in html
    assert stored_listing(listing.id).status == "published"


def test_publishing_an_incomplete_draft_explains_what_is_missing(client):
    owner = owner_with_login(client)
    listing = listing_service.create_draft(owner, {"title": "Only a title so far"})

    act(client, listing.id, "publish")

    html = dashboard(client)
    assert "Please fill in" in html
    assert "monthly rent" in html
    assert ">Draft<" in html
    assert stored_listing(listing.id).status == "draft"


def test_an_owner_must_confirm_their_email_before_publishing(client):
    owner = owner_with_login(client, verified=False)
    listing = draft_for(owner)

    act(client, listing.id, "publish")
    assert "before publishing" in dashboard(client)
    assert stored_listing(listing.id).status == "draft"

    owner.email_verified_at = utc_now()
    db.session.commit()
    act(client, listing.id, "publish")
    assert "Your listing is live" in dashboard(client)


def test_pause_resume_rented_relist_and_renew_work_from_the_dashboard(client):
    owner = owner_with_login(client)
    listing = draft_for(owner)
    act(client, listing.id, "publish")
    dashboard(client)

    act(client, listing.id, "pause")
    html = dashboard(client)
    assert "Listing paused" in html and ">Paused<" in html

    act(client, listing.id, "resume")
    html = dashboard(client)
    assert "live again" in html and ">Live<" in html

    act(client, listing.id, "rented")
    html = dashboard(client)
    assert "Marked as rented" in html and ">Rented<" in html
    assert ">Relist<" in html

    act(client, listing.id, "resume")
    assert ">Live<" in dashboard(client)

    act(client, listing.id, "renew")
    assert "Renewed" in dashboard(client)


def test_the_buttons_follow_the_status_of_the_listing(client):
    owner = owner_with_login(client)
    listing = draft_for(owner)

    draft_html = dashboard(client)
    assert f"/owner/listings/{listing.id}/publish" in draft_html
    assert "Delete draft" in draft_html
    assert ">Pause<" not in draft_html

    listing_service.publish(owner, listing.id)
    live_html = dashboard(client)
    for label in (">Pause<", ">Mark rented<", ">Renew<", "Remove listing"):
        assert label in live_html, label
    assert ">Publish<" not in live_html

    listing_service.pause(owner, listing.id)
    paused_html = dashboard(client)
    assert ">Resume<" in paused_html
    assert ">Pause<" not in paused_html


def test_a_button_that_does_not_fit_shows_a_message_and_odd_requests_are_refused(client):
    owner = owner_with_login(client)
    listing = draft_for(owner)

    act(client, listing.id, "pause")
    assert "Only a published listing can be paused" in dashboard(client)

    assert act(client, listing.id, "explode").status_code == 404
    assert client.get(f"/owner/listings/{listing.id}/publish").status_code == 405


def test_removing_a_draft_deletes_it_and_removing_a_live_listing_hides_it(client):
    owner = owner_with_login(client)
    draft = draft_for(owner, title="A draft to delete now")
    live = draft_for(owner, title="A live listing to remove")
    listing_service.publish(owner, live.id)
    draft_id, live_id = draft.id, live.id

    act(client, draft_id, "remove")
    assert "Draft deleted" in dashboard(client)
    assert stored_listing(draft_id) is None

    act(client, live_id, "remove")
    html = dashboard(client)
    assert "Listing removed" in html
    assert "A live listing to remove" not in html
    assert stored_listing(live_id).status == "removed"


def test_the_remove_buttons_ask_first(client):
    owner = owner_with_login(client)
    draft = draft_for(owner, title="A draft here to delete")
    live = draft_for(owner, title="A live listing to remove")
    listing_service.publish(owner, live.id)

    html = dashboard(client)

    assert 'data-confirm="This draft will be deleted for good' in html
    assert 'data-confirm="This listing will be removed and hidden from everyone' in html
    assert f"/owner/listings/{draft.id}/remove" in html
    assert f"/owner/listings/{live.id}/remove" in html


def test_the_buttons_need_a_security_token(client):
    owner = owner_with_login(client)
    listing = draft_for(owner)

    response = client.post(f"/owner/listings/{listing.id}/publish")

    assert response.status_code == 400
    assert stored_listing(listing.id).status == "draft"


def test_creating_many_listings_quickly_is_limited(client):
    owner_with_login(client)
    limit = int(rate_limits.CREATE_LISTING_PER_USER.split()[0])

    for number in range(limit):
        response = post_form(client, "/owner/listings/new", {"title": f"Listing number {number} here"})
        assert response.status_code == 302, number

    blocked = post_form(client, "/owner/listings/new", {"title": "One listing too many"})
    assert blocked.status_code == 429
    assert db.session.scalar(db.select(db.func.count(Property.id))) == limit


def test_the_owner_pages_have_labelled_fields_and_no_inline_styles(client):
    owner = owner_with_login(client)
    listing = draft_for(owner)

    pages = [
        dashboard(client),
        page(client, "/owner/listings/new"),
        page(client, f"/owner/listings/{listing.id}/edit"),
    ]

    for html in pages:
        for identifier in visible_fields(html):
            assert identifier is not None
            assert f'for="{identifier}"' in html, identifier
        assert ' style="' not in html
        assert re.search(r"<script(?![^>]*\bsrc=)", html) is None