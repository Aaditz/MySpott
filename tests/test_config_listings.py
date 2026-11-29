"""Tests for the listing settings."""

import pytest

from app.config import BaseConfig, ConfigError, validate_config

DEVELOPMENT = {
    "SECRET_KEY": "abc",
    "ENVIRONMENT": "development",
    "SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://user:pass@localhost:5432/myspott_dev",
}


def test_listing_settings_have_the_decided_defaults():
    assert BaseConfig.MAX_PUBLISHED_LISTINGS_PER_OWNER == 10
    assert BaseConfig.LISTING_LIFETIME_DAYS == 60


def test_listing_settings_must_be_at_least_one():
    for setting in ("MAX_PUBLISHED_LISTINGS_PER_OWNER", "LISTING_LIFETIME_DAYS"):
        for bad in (0, -5):
            with pytest.raises(ConfigError, match=setting):
                validate_config({**DEVELOPMENT, setting: bad})


def test_sensible_listing_settings_are_accepted():
    validate_config(
        {**DEVELOPMENT, "MAX_PUBLISHED_LISTINGS_PER_OWNER": 25, "LISTING_LIFETIME_DAYS": 30}
    )
    validate_config(DEVELOPMENT)