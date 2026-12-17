"""Tests for what owners can do with listings (real PostgreSQL test database)."""

import time
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import Property
from app.models.user import utc_now
from app.services import auth_service, listing_service
from app.services.listing_service import ListingActionError, ListingNotFound
from app.services.validation import ValidationError
from tests.helpers import GOOD_PASSWORD, create_user

PHONE = "+919876543210"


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


def make_owner(email="owner@example.com", phone=PHONE):
    owner = auth_service.register_user("Olive Owner", email, GOOD_PASSWORD, role="owner")
    owner.whatsapp_e164 = phone
    owner.email_verified_at = utc_now()
    db.session.commit()
    return owner


def draft(owner, **overrides):
    return listing_service.create_draft(owner, complete_form(**overrides))


def live(owner, **overrides):
    return listing_service.publish(owner, draft(owner, **overrides).id)


def listing_count():
    return db.session.scalar(db.select(db.func.count(Property.id)))


def seconds_from_now(moment):
    return (moment - utc_now()).total_seconds()


# ----------------------------------------------------------------- creating drafts

def test_a_complete_form_becomes_a_draft_with_proper_values(app):
    owner = make_owner()

    listing = draft(owner)

    assert listing.id is not None
    assert listing.owner_id == owner.id
    assert listing.status == "draft"
    assert listing.monthly_rent == 18500
    assert listing.security_deposit == 55500
    assert listing.available_from == date.today() + timedelta(days=14)


def test_a_draft_needs_only_a_title(app):
    owner = make_owner()

    listing = listing_service.create_draft(owner, {"title": "A half written listing"})

    assert listing.status == "draft"
    assert listing.monthly_rent is None


def test_a_draft_without_a_title_is_refused(app):
    owner = make_owner()

    with pytest.raises(ValidationError) as error:
        listing_service.create_draft(owner, {"monthly_rent": "15000"})

    assert "title" in error.value.errors
    assert listing_count() == 0


def test_wrong_values_are_reported_together_and_nothing_is_saved(app):
    owner = make_owner()

    with pytest.raises(ValidationError) as error:
        draft(owner, monthly_rent="cheap", postal_code="1")

    assert {"monthly_rent", "postal_code"} <= set(error.value.errors)
    assert listing_count() == 0


def test_only_owners_can_create_listings(app):
    seeker = create_user()
    admin = auth_service.create_admin("Site Admin", "admin@example.com", GOOD_PASSWORD)

    for person in (seeker, admin):
        with pytest.raises(ListingActionError):
            listing_service.create_draft(person, complete_form())
    assert listing_count() == 0


# ------------------------------------------------------------------------ editing

def test_editing_changes_values_and_a_blank_clears_an_optional_detail(app):
    owner = make_owner()
    listing = draft(owner, maintenance_charge="1,500")
    assert listing.maintenance_charge == 1500

    listing_service.update_listing(
        owner, listing.id, complete_form(monthly_rent="19,000", maintenance_charge="")
    )

    assert listing.monthly_rent == 19000
    assert listing.maintenance_charge is None


def test_a_title_cannot_be_removed_by_editing(app):
    owner = make_owner()
    listing = draft(owner)

    with pytest.raises(ValidationError) as error:
        listing_service.update_listing(owner, listing.id, complete_form(title=""))

    assert "title" in error.value.errors
    assert listing.title == "Spacious 1BHK near the metro"


def test_nobody_can_edit_someone_elses_listing(app):
    owner = make_owner()
    other = make_owner(email="other@example.com")
    listing = draft(owner)

    with pytest.raises(ListingNotFound):
        listing_service.update_listing(other, listing.id, complete_form(monthly_rent="1,000"))
    with pytest.raises(ListingNotFound):
        listing_service.update_listing(owner, 999999, complete_form())
    assert listing.monthly_rent == 18500


def test_a_live_listing_cannot_lose_a_required_detail(app):
    owner = make_owner()
    listing = live(owner)

    with pytest.raises(ListingActionError) as error:
        listing_service.update_listing(owner, listing.id, complete_form(monthly_rent=""))

    assert "monthly rent" in error.value.message
    db.session.refresh(listing)
    assert listing.monthly_rent == 18500

    listing_service.update_listing(owner, listing.id, complete_form(monthly_rent="19,500"))
    assert listing.monthly_rent == 19500


# ---------------------------------------------------------------------- publishing

def test_publishing_makes_a_complete_draft_live_for_sixty_days(app):
    owner = make_owner()
    listing = draft(owner)

    listing_service.publish(owner, listing.id)

    assert listing.status == "published"
    assert listing.first_published_at is not None
    expected = timedelta(days=60).total_seconds()
    assert abs(seconds_from_now(listing.expires_at) - expected) < 60


def test_an_incomplete_draft_cannot_be_published_and_the_message_names_what_is_missing(app):
    owner = make_owner()
    listing = listing_service.create_draft(owner, {"title": "Only a title so far"})

    with pytest.raises(ListingActionError) as error:
        listing_service.publish(owner, listing.id)

    assert "monthly rent" in error.value.message
    assert "PIN code" in error.value.message
    assert listing.status == "draft"


def test_a_1rk_needs_its_kitchen_answers_to_be_published(app):
    owner = make_owner()
    listing = draft(owner, property_type="1RK")

    with pytest.raises(ListingActionError) as error:
        listing_service.publish(owner, listing.id)
    assert "whether there is a kitchen" in error.value.message

    listing_service.update_listing(
        owner, listing.id, complete_form(property_type="1RK", kitchen_available="yes", kitchen_type="integrated")
    )
    assert listing_service.publish(owner, listing.id).status == "published"


def test_an_owner_without_a_phone_number_cannot_publish(app):
    owner = make_owner(phone=None)
    listing = draft(owner)

    with pytest.raises(ListingActionError) as error:
        listing_service.publish(owner, listing.id)
    assert "phone number" in error.value.message

    owner.whatsapp_e164 = PHONE
    db.session.commit()
    assert listing_service.publish(owner, listing.id).status == "published"


def test_the_limit_on_published_listings_is_enforced_per_owner(app):
    app.config["MAX_PUBLISHED_LISTINGS_PER_OWNER"] = 2
    owner = make_owner()
    other = make_owner(email="other@example.com")
    first = live(owner)
    live(owner)
    third = draft(owner)

    with pytest.raises(ListingActionError) as error:
        listing_service.publish(owner, third.id)
    assert "at most 2" in error.value.message

    listing_service.pause(owner, first.id)  # frees a place
    assert listing_service.publish(owner, third.id).status == "published"
    assert live(other).status == "published"  # other owners are not affected


def test_only_a_draft_can_be_published(app):
    owner = make_owner()
    listing = live(owner)

    with pytest.raises(ListingActionError):
        listing_service.publish(owner, listing.id)

def test_an_owner_must_confirm_their_email_before_publishing(app):
    owner = make_owner()
    owner.email_verified_at = None
    db.session.commit()
    listing = draft(owner)

    with pytest.raises(ListingActionError) as error:
        listing_service.publish(owner, listing.id)
    assert "confirm your email address" in error.value.message

    owner.email_verified_at = utc_now()
    db.session.commit()
    assert listing_service.publish(owner, listing.id).status == "published"


# ------------------------------------------------------ pausing, renting, resuming

def test_a_published_listing_can_be_paused_and_resumed(app):
    owner = make_owner()
    listing = live(owner)
    expiry = listing.expires_at

    listing_service.pause(owner, listing.id)
    assert listing.status == "paused"

    listing_service.resume(owner, listing.id)
    assert listing.status == "published"
    assert listing.expires_at == expiry  # still valid, so it is kept


def test_resuming_after_the_listing_expired_starts_a_new_lifetime(app):
    owner = make_owner()
    listing = live(owner)
    listing_service.pause(owner, listing.id)
    listing.expires_at = utc_now() - timedelta(days=2)
    db.session.commit()

    listing_service.resume(owner, listing.id)

    assert abs(seconds_from_now(listing.expires_at) - timedelta(days=60).total_seconds()) < 60


def test_resuming_respects_the_limit_too(app):
    app.config["MAX_PUBLISHED_LISTINGS_PER_OWNER"] = 1
    owner = make_owner()
    first = live(owner)
    listing_service.pause(owner, first.id)
    live(owner, title="A second lovely home here")

    with pytest.raises(ListingActionError) as error:
        listing_service.resume(owner, first.id)
    assert "at most 1" in error.value.message


def test_pausing_needs_a_published_listing(app):
    owner = make_owner()
    listing = draft(owner)

    with pytest.raises(ListingActionError):
        listing_service.pause(owner, listing.id)


def test_a_listing_can_be_marked_rented_and_relisted(app):
    owner = make_owner()
    listing = live(owner)

    listing_service.mark_rented(owner, listing.id)
    assert listing.status == "rented"

    listing_service.resume(owner, listing.id)
    assert listing.status == "published"

    listing_service.pause(owner, listing.id)
    listing_service.mark_rented(owner, listing.id)  # a paused listing can be rented too
    assert listing.status == "rented"


def test_a_draft_cannot_be_marked_rented_or_resumed(app):
    owner = make_owner()
    listing = draft(owner)

    with pytest.raises(ListingActionError):
        listing_service.mark_rented(owner, listing.id)
    with pytest.raises(ListingActionError):
        listing_service.resume(owner, listing.id)


# ----------------------------------------------------------------------- renewing

def test_renewing_starts_the_sixty_days_again(app):
    owner = make_owner()
    listing = live(owner)
    listing.expires_at = utc_now() + timedelta(days=5)
    db.session.commit()

    listing_service.renew(owner, listing.id)

    assert abs(seconds_from_now(listing.expires_at) - timedelta(days=60).total_seconds()) < 60


def test_an_expired_published_listing_can_be_renewed(app):
    owner = make_owner()
    listing = live(owner)
    listing.expires_at = utc_now() - timedelta(days=3)
    db.session.commit()

    listing_service.renew(owner, listing.id)

    assert listing.expires_at > utc_now()


def test_only_a_published_listing_can_be_renewed(app):
    owner = make_owner()
    listing = draft(owner)
    with pytest.raises(ListingActionError):
        listing_service.renew(owner, listing.id)

    live_listing = live(owner, title="Another lovely home here")
    listing_service.pause(owner, live_listing.id)
    with pytest.raises(ListingActionError):
        listing_service.renew(owner, live_listing.id)


# ------------------------------------------------------------------------ removing

def test_removing_a_draft_deletes_it_for_good(app):
    owner = make_owner()
    listing = draft(owner)
    listing_id = listing.id

    assert listing_service.remove(owner, listing_id) == "deleted"

    assert db.session.get(Property, listing_id) is None


def test_removing_a_live_listing_hides_it_but_keeps_the_record(app):
    owner = make_owner()
    listing = live(owner)
    listing_id = listing.id

    assert listing_service.remove(owner, listing_id) == "removed"

    assert db.session.get(Property, listing_id).status == "removed"
    assert listing_service.list_owner_listings(owner) == []
    for action in (listing_service.pause, listing_service.publish, listing_service.renew, listing_service.remove):
        with pytest.raises(ListingNotFound):
            action(owner, listing_id)


def test_nobody_can_act_on_someone_elses_listing(app):
    owner = make_owner()
    other = make_owner(email="other@example.com")
    listing = live(owner)

    for action in (
        listing_service.pause,
        listing_service.resume,
        listing_service.mark_rented,
        listing_service.renew,
        listing_service.remove,
        listing_service.publish,
    ):
        with pytest.raises(ListingNotFound):
            action(other, listing.id)
    assert listing.status == "published"


# --------------------------------------------------------------------------- lists

def test_an_owner_sees_only_their_own_listings_newest_change_first(app):
    owner = make_owner()
    other = make_owner(email="other@example.com")
    first = draft(owner, title="The first listing here")
    time.sleep(0.02)
    second = draft(owner, title="The second listing here")
    draft(other, title="Somebody else's listing")
    removed = live(owner, title="A listing to be removed")
    listing_service.remove(owner, removed.id)
    assert [item.id for item in listing_service.list_owner_listings(owner)] == [second.id, first.id]

    time.sleep(0.02)
    listing_service.update_listing(owner, first.id, complete_form(title="The first listing, updated"))

    assert [item.id for item in listing_service.list_owner_listings(owner)] == [first.id, second.id]