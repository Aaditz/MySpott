"""Tests for the photo rules (no database needed)."""

from app.services import image_rules as rules


def test_a_1rk_needs_a_room_and_a_bathroom_and_a_kitchen_only_if_it_has_one():
    assert rules.required_categories("1RK") == ["room", "bathroom"]
    assert rules.required_categories("1RK", kitchen_available=False) == ["room", "bathroom"]
    assert rules.required_categories("1RK", kitchen_available=True) == ["room", "bathroom", "kitchen"]


def test_bigger_homes_need_one_photo_for_each_bedroom_and_the_main_rooms():
    assert rules.required_categories("1BHK") == ["bedroom_1", "hall", "kitchen", "bathroom"]
    assert rules.required_categories("2BHK") == ["bedroom_1", "bedroom_2", "hall", "kitchen", "bathroom"]
    assert rules.required_categories("3BHK") == [
        "bedroom_1", "bedroom_2", "bedroom_3", "hall", "kitchen", "bathroom",
    ]


def test_nothing_is_required_until_the_home_type_is_known():
    for unknown in [None, "", "villa"]:
        assert rules.required_categories(unknown) == []
        assert rules.allowed_categories(unknown) == []


def test_the_required_photos_follow_the_number_of_bedrooms_in_the_listing_rules():
    from app.services import listing_options

    for home_type, bedrooms in listing_options.BEDROOMS.items():
        if home_type == "1RK":
            continue
        required = rules.required_categories(home_type)
        assert len([name for name in required if name.startswith("bedroom_")]) == bedrooms, home_type


def test_owners_can_also_add_optional_photos_but_not_a_kitchen_to_a_1rk_without_one():
    allowed = rules.allowed_categories("2BHK")
    assert allowed[:5] == rules.required_categories("2BHK")
    assert allowed[5:] == ["balcony", "exterior", "other"]
    assert "kitchen" not in rules.allowed_categories("1RK")
    assert "kitchen" in rules.allowed_categories("1RK", kitchen_available=True)
    assert "bedroom_3" not in allowed


def test_every_category_has_words_and_every_allowed_category_is_known():
    assert set(rules.IMAGE_CATEGORY_LABELS) == set(rules.IMAGE_CATEGORIES)
    for home_type in ("1RK", "1BHK", "2BHK", "3BHK"):
        for name in rules.allowed_categories(home_type, kitchen_available=True):
            assert name in rules.IMAGE_CATEGORIES, name


def test_missing_categories_are_the_required_ones_without_a_photo():
    present = ["bedroom_1", "hall", "balcony"]

    assert rules.missing_categories("2BHK", None, present) == ["bedroom_2", "kitchen", "bathroom"]
    assert rules.missing_categories("1BHK", None, ["bedroom_1", "hall", "kitchen", "bathroom"]) == []
    assert rules.missing_categories("1RK", True, ["room", "bathroom"]) == ["kitchen"]
    assert rules.missing_categories("1RK", False, ["room", "bathroom"]) == []


def test_categories_are_described_in_plain_words():
    assert rules.category_words(["bedroom_2", "hall"]) == "Bedroom 2, Hall or living room"
    assert rules.category_words([]) == ""


def test_the_limits_are_the_decided_ones():
    assert rules.MAX_IMAGES_PER_LISTING == 15
    assert rules.MAX_UPLOAD_BYTES == 5 * 1024 * 1024
    assert rules.ALLOWED_IMAGE_TYPES == ("image/jpeg", "image/png", "image/webp")