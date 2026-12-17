"""Tests for the small listing helpers (no database needed)."""

from datetime import datetime, timedelta, timezone

from app.services import listing_rules as rules

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def test_missing_details_are_named_in_plain_words():
    assert rules.missing_text(["monthly_rent", "postal_code"]) == "monthly rent, PIN code"
    assert rules.missing_text(["kitchen_available"]) == "whether there is a kitchen"
    assert rules.missing_text([]) == ""


def test_expiry_is_described_in_days():
    assert rules.expiry_text(NOW + timedelta(days=60), NOW) == "Expires in 60 days"
    assert rules.expiry_text(NOW + timedelta(days=12), NOW) == "Expires in 12 days"
    assert rules.expiry_text(NOW + timedelta(days=12, hours=1), NOW) == "Expires in 13 days"
    assert rules.expiry_text(NOW + timedelta(days=1, seconds=1), NOW) == "Expires in 2 days"


def test_a_listing_that_ends_within_a_day_says_today():
    assert rules.expiry_text(NOW + timedelta(days=1), NOW) == "Expires today"
    assert rules.expiry_text(NOW + timedelta(hours=3), NOW) == "Expires today"


def test_an_expired_listing_says_how_long_ago():
    assert rules.expiry_text(NOW - timedelta(hours=1), NOW) == "Expired today"
    assert rules.expiry_text(NOW - timedelta(days=1, hours=1), NOW) == "Expired 1 day ago"
    assert rules.expiry_text(NOW - timedelta(days=3, hours=2), NOW) == "Expired 3 days ago"


def test_no_expiry_date_gives_no_text():
    assert rules.expiry_text(None, NOW) == ""


def test_is_expired():
    assert rules.is_expired(NOW - timedelta(seconds=1), NOW) is True
    assert rules.is_expired(NOW, NOW) is True
    assert rules.is_expired(NOW + timedelta(seconds=1), NOW) is False
    assert rules.is_expired(None, NOW) is False



def test_every_status_has_words_and_a_badge_style():
    from app.services import listing_options

    for status in listing_options.STATUSES:
        assert status in rules.STATUS_LABELS, status
        assert status in rules.STATUS_BADGE_CLASSES, status
    assert rules.STATUS_LABELS["published"] == "Live"