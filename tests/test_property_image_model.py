"""Tests for the PropertyImage model and its database rules (real PostgreSQL test database)."""

import itertools

from sqlalchemy.exc import DataError, IntegrityError

from app.extensions import db
from app.models import Property, PropertyImage
from app.services import image_rules
from tests.property_helpers import make_property

_numbers = itertools.count(1)


def image_values(**overrides):
    number = next(_numbers)
    values = {
        "category": "bedroom_1",
        "storage_key": f"listings/1/photo-{number}.jpg",
        "thumbnail_key": f"listings/1/photo-{number}-thumb.jpg",
        "mime_type": "image/jpeg",
        "size_bytes": 350_000,
        "width": 1600,
        "height": 1200,
        "perceptual_hash": f"{number:016x}",
        "position": 0,
    }
    values.update(overrides)
    return values


def save_listing(user_factory, email="owner@example.com"):
    owner = user_factory(role="owner", email=email)
    db.session.add(owner)
    db.session.commit()
    listing = make_property(owner)
    db.session.add(listing)
    db.session.commit()
    return listing


def refused(image):
    """True if the database refuses to save this photo record."""
    db.session.add(image)
    try:
        db.session.commit()
    except (DataError, IntegrityError):
        db.session.rollback()
        return True
    return False


def test_a_photo_record_can_be_saved_with_sensible_defaults(app, user_factory):
    listing = save_listing(user_factory)
    image = PropertyImage(property_id=listing.id, **image_values())

    db.session.add(image)
    db.session.commit()

    assert image.id is not None
    assert image.created_at is not None
    assert image.quality_score is None
    assert image.position == 0


def test_every_photo_category_is_accepted(app, user_factory):
    listing = save_listing(user_factory)

    for category in image_rules.IMAGE_CATEGORIES:
        assert not refused(PropertyImage(property_id=listing.id, **image_values(category=category))), category


def test_wrong_values_are_refused_by_the_database(app, user_factory):
    listing = save_listing(user_factory)
    bad_values = [
        {"category": "garage"},
        {"mime_type": "image/gif"},
        {"size_bytes": 0},
        {"width": 0},
        {"height": 0},
        {"perceptual_hash": "a" * 15},
        {"perceptual_hash": "a" * 17},
        {"position": -1},
    ]

    for overrides in bad_values:
        assert refused(PropertyImage(property_id=listing.id, **image_values(**overrides))), overrides


def test_two_photos_cannot_share_a_file(app, user_factory):
    listing = save_listing(user_factory)
    first = image_values()
    db.session.add(PropertyImage(property_id=listing.id, **first))
    db.session.commit()

    assert refused(PropertyImage(property_id=listing.id, **image_values(storage_key=first["storage_key"])))
    assert refused(PropertyImage(property_id=listing.id, **image_values(thumbnail_key=first["thumbnail_key"])))


def test_the_same_picture_cannot_be_added_twice_to_one_listing_but_can_to_another(app, user_factory):
    one = save_listing(user_factory)
    two = save_listing(user_factory, email="other@example.com")
    shared_hash = "abcdef0123456789"
    db.session.add(PropertyImage(property_id=one.id, **image_values(perceptual_hash=shared_hash)))
    db.session.commit()

    assert refused(PropertyImage(property_id=one.id, **image_values(perceptual_hash=shared_hash)))
    assert not refused(PropertyImage(property_id=two.id, **image_values(perceptual_hash=shared_hash)))


def test_photos_come_back_in_their_order(app, user_factory):
    listing = save_listing(user_factory)
    for position, category in [(2, "bathroom"), (0, "bedroom_1"), (1, "hall")]:
        db.session.add(PropertyImage(property_id=listing.id, **image_values(category=category, position=position)))
    db.session.commit()
    db.session.expire_all()

    listing = db.session.get(Property, listing.id)

    assert [image.category for image in listing.images] == ["bedroom_1", "hall", "bathroom"]


def test_deleting_a_listing_deletes_its_photo_records(app, user_factory):
    listing = save_listing(user_factory)
    db.session.add_all([PropertyImage(property_id=listing.id, **image_values()) for _ in range(3)])
    db.session.commit()

    db.session.delete(listing)
    db.session.commit()

    assert db.session.scalar(db.select(db.func.count(PropertyImage.id))) == 0