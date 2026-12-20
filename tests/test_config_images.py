"""Tests for the photo settings."""

import os

from app.config import BaseConfig, TestingConfig


def test_photos_are_required_to_publish_by_default_but_not_in_the_older_tests():
    assert BaseConfig.PHOTOS_REQUIRED_TO_PUBLISH is True
    assert TestingConfig.PHOTOS_REQUIRED_TO_PUBLISH is False


def test_pictures_are_stored_in_an_absolute_folder_and_tests_use_their_own():
    assert os.path.isabs(BaseConfig.IMAGE_STORAGE_PATH)
    assert os.path.isabs(TestingConfig.IMAGE_STORAGE_PATH)
    assert TestingConfig.IMAGE_STORAGE_PATH != BaseConfig.IMAGE_STORAGE_PATH