"""Tests for phone number handling (no database needed)."""

from app.services.phone import display_phone, normalise_phone


def test_indian_numbers_are_understood_in_many_spellings():
    for text in [
        "9876543210", "98765 43210", "09876543210", "+91 98765 43210", "+91-98765-43210",
        "919876543210", "(98765) 43210", " 98765.43210 ", "+919876543210",
    ]:
        assert normalise_phone(text) == ("+919876543210", None), text


def test_international_numbers_need_the_plus_and_country_code():
    assert normalise_phone("+1 415 555 2671") == ("+14155552671", None)
    assert normalise_phone("+44 7911 123456") == ("+447911123456", None)
    assert normalise_phone("+971 50 123 4567") == ("+971501234567", None)


def test_blank_means_not_given_and_is_not_an_error():
    for blank in [None, "", "   "]:
        assert normalise_phone(blank) == (None, None), repr(blank)


def test_wrong_indian_numbers_are_refused_with_a_helpful_message():
    for bad in ["5876543210", "+91 58765 43210", "+91 98765", "98765", "1234567890"]:
        number, error = normalise_phone(bad)
        assert number is None and error, bad
    assert "start with 6, 7, 8 or 9" in normalise_phone("5876543210")[1]


def test_numbers_that_make_no_sense_are_refused():
    for bad in [
        "98765 4321a", "abc", "+", "++919876543210", "91+9876543210", "+0 123456789",
        "+123", "+1234567890123456", "009876543210", "98765-43210-1", "<script>",
    ]:
        number, error = normalise_phone(bad)
        assert number is None and error, bad


def test_numbers_are_shown_in_a_friendly_way():
    assert display_phone("+919876543210") == "+91 98765 43210"
    assert display_phone("+14155552671") == "+14155552671"
    assert display_phone(None) == ""
    assert display_phone("") == ""