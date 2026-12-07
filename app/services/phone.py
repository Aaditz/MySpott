"""Phone numbers: turn what people type into one standard form (E.164, like +919876543210).

Pure Python, no database.
"""

import re

_ALLOWED_CHARACTERS = re.compile(r"^[0-9 ()+.\-]+$")
INDIA_MESSAGE = "Indian mobile numbers have 10 digits and start with 6, 7, 8 or 9."
GENERAL_MESSAGE = (
    "Please enter a 10-digit Indian mobile number, or an international number starting with + "
    "and the country code."
)


def _indian_number(national_digits):
    if re.fullmatch(r"[6-9][0-9]{9}", national_digits):
        return "+91" + national_digits, None
    return None, INDIA_MESSAGE


def normalise_phone(raw):
    """'98765 43210' -> ('+919876543210', None). Returns (number, error).

    A blank value gives (None, None): the caller decides whether the number is required.
    Numbers without a + are treated as Indian. Other countries need the + and country code.
    """
    if raw is None or str(raw).strip() == "":
        return None, None

    text = str(raw).strip()
    if not _ALLOWED_CHARACTERS.match(text):
        return None, "Phone numbers can only contain digits, spaces, brackets, dashes and a leading +."
    if "+" in text and not text.startswith("+"):
        return None, GENERAL_MESSAGE
    if text.count("+") > 1:
        return None, GENERAL_MESSAGE

    digits = re.sub(r"\D", "", text)

    if text.startswith("+"):
        if digits.startswith("91"):
            return _indian_number(digits[2:])
        if not 8 <= len(digits) <= 15 or digits.startswith("0"):
            return None, GENERAL_MESSAGE
        return "+" + digits, None

    if len(digits) == 10:
        return _indian_number(digits)
    if len(digits) == 11 and digits.startswith("0"):
        return _indian_number(digits[1:])
    if len(digits) == 12 and digits.startswith("91"):
        return _indian_number(digits[2:])
    return None, GENERAL_MESSAGE


def display_phone(e164):
    """'+919876543210' -> '+91 98765 43210'. Other numbers are shown as they are stored."""
    if not e164:
        return ""
    if e164.startswith("+91") and len(e164) == 13:
        return f"+91 {e164[3:8]} {e164[8:]}"
    return e164