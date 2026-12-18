"""Everything an owner can do with a listing.

The pages call these functions; the rules live here, in one place. Every function that
works on an existing listing first checks that it belongs to the owner.
"""

from datetime import timedelta

from flask import current_app
from sqlalchemy import func, select

from app.extensions import db
from app.models import Property, User
from app.models.user import utc_now
from app.services import listing_rules as rules
from app.services import listing_validation
from app.services.validation import ValidationError


class ListingNotFound(Exception):
    """No such listing for this owner.

    Also raised for other people's listings and for removed ones, so nobody can use it to
    find out whether a listing exists.
    """


class ListingActionError(Exception):
    """The action is not allowed right now. The message is safe to show to the owner."""

    def __init__(self, message):
        self.message = message
        super().__init__(message)


# ----------------------------------------------------------------------- finding

def get_owned_listing(owner, listing_id):
    listing = db.session.get(Property, listing_id) if isinstance(listing_id, int) else None
    if listing is None or listing.owner_id != owner.id or listing.status == "removed":
        raise ListingNotFound()
    return listing


def list_owner_listings(owner):
    """The owner's listings, most recently changed first. Removed ones are not shown."""
    return db.session.scalars(
        select(Property)
        .where(Property.owner_id == owner.id, Property.status != "removed")
        .order_by(Property.updated_at.desc(), Property.id.desc())
    ).all()


# ------------------------------------------------------------- create and change

def _clean(raw_values, today):
    cleaned, errors = listing_validation.clean_listing_fields(raw_values, today=today)
    if cleaned["title"] is None and "title" not in errors:
        errors["title"] = "Please give your listing a title, so you can find it again."
    if errors:
        raise ValidationError(errors)
    return cleaned


def create_draft(owner, raw_values, today=None):
    """Save a new draft. Only a title is needed; everything else can be filled in later."""
    if owner.role != User.ROLE_OWNER:
        raise ListingActionError("Only owners can create listings.")
    cleaned = _clean(raw_values, today)
    listing = Property(owner_id=owner.id, **cleaned)
    db.session.add(listing)
    db.session.commit()
    return listing


def update_listing(owner, listing_id, raw_values, today=None):
    """Save changes. A listing that is no longer a draft must keep all its required details."""
    listing = get_owned_listing(owner, listing_id)
    cleaned = _clean(raw_values, today)
    if not listing.is_draft:
        missing = listing_validation.missing_for_publish(cleaned)
        if missing:
            raise ListingActionError(
                "A listing that is not a draft must keep its required details. "
                f"Please fill in: {rules.missing_text(missing)}."
            )
    for name, value in cleaned.items():
        setattr(listing, name, value)
    db.session.commit()
    return listing


# ----------------------------------------------------------------------- going live

def _lifetime():
    return timedelta(days=current_app.config["LISTING_LIFETIME_DAYS"])


def _published_count(owner, leaving_out):
    return db.session.scalar(
        select(func.count(Property.id)).where(
            Property.owner_id == owner.id,
            Property.status == "published",
            Property.id != leaving_out.id,
        )
    )


def publish_problems(owner, listing):
    """Everything that stops this listing from going live, as sentences for the owner.

    Later phases add their own rules here (photos in Phase 6, the map pin in Phase 9).
    """
    problems = []

    missing = listing_validation.missing_for_publish(listing)
    if missing:
        problems.append(f"Please fill in: {rules.missing_text(missing)}.")

    if not owner.is_email_verified:
        problems.append(
            "Please confirm your email address before publishing. We sent you a link when you signed up."
        )
    if not owner.whatsapp_e164:
        problems.append("Please add your phone number on the My account page before publishing.")

    limit = current_app.config["MAX_PUBLISHED_LISTINGS_PER_OWNER"]
    if _published_count(owner, listing) >= limit:
        problems.append(
            f"You can have at most {limit} published listings at a time. Pause or remove one first."
        )
    return problems


def _go_live(owner, listing):
    # Lock the owner's row, so two publishes at the same moment cannot both squeeze past the limit.
    db.session.execute(select(User.id).where(User.id == owner.id).with_for_update())

    problems = publish_problems(owner, listing)
    if problems:
        raise ListingActionError(" ".join(problems))

    now = utc_now()
    listing.status = "published"
    if listing.first_published_at is None:
        listing.first_published_at = now
    if listing.expires_at is None or listing.expires_at <= now:
        listing.expires_at = now + _lifetime()
    db.session.commit()


def _require_status(listing, allowed, message):
    if listing.status not in allowed:
        raise ListingActionError(message)


def publish(owner, listing_id):
    """Make a draft live straight away, if it meets every requirement."""
    listing = get_owned_listing(owner, listing_id)
    _require_status(
        listing, ("draft",), "Only a draft can be published. Use Resume for a paused or rented listing."
    )
    _go_live(owner, listing)
    return listing


def resume(owner, listing_id):
    """Bring a paused or rented listing back. The same requirements apply as for publishing."""
    listing = get_owned_listing(owner, listing_id)
    _require_status(
        listing, ("paused", "rented"), "Only a paused or rented listing can be resumed."
    )
    _go_live(owner, listing)
    return listing


def pause(owner, listing_id):
    listing = get_owned_listing(owner, listing_id)
    _require_status(listing, ("published",), "Only a published listing can be paused.")
    listing.status = "paused"
    db.session.commit()
    return listing


def mark_rented(owner, listing_id):
    listing = get_owned_listing(owner, listing_id)
    _require_status(
        listing, ("published", "paused"), "Only a published or paused listing can be marked as rented."
    )
    listing.status = "rented"
    db.session.commit()
    return listing


def renew(owner, listing_id):
    """Start the listing's lifetime again from today."""
    listing = get_owned_listing(owner, listing_id)
    _require_status(listing, ("published",), "Only a published listing can be renewed.")
    listing.expires_at = utc_now() + _lifetime()
    db.session.commit()
    return listing


def remove(owner, listing_id):
    """Delete a draft for good ('deleted'), or take a live listing out of sight ('removed').

    A listing that was ever published is kept in the database, for moderation and history.
    """
    listing = get_owned_listing(owner, listing_id)
    if listing.is_draft:
        db.session.delete(listing)
        db.session.commit()
        return "deleted"
    listing.status = "removed"
    db.session.commit()
    return "removed"