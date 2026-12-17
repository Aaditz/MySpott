"""Small pure helpers about listings: words for messages and for expiry dates."""

import math
from datetime import timedelta

from app.services import listing_options as options


def missing_text(names):
    """['monthly_rent', 'postal_code'] -> 'monthly rent, PIN code'."""
    return ", ".join(options.FIELD_LABELS[name] for name in names)


def is_expired(expires_at, now):
    return expires_at is not None and expires_at <= now


def expiry_text(expires_at, now):
    """'Expires in 12 days', 'Expires today', 'Expired 3 days ago'. Empty if there is no date."""
    if expires_at is None:
        return ""
    remaining = expires_at - now
    if remaining > timedelta(0):
        if remaining <= timedelta(days=1):
            return "Expires today"
        return f"Expires in {math.ceil(remaining / timedelta(days=1))} days"
    days_ago = (now - expires_at) // timedelta(days=1)
    if days_ago == 0:
        return "Expired today"
    return "Expired 1 day ago" if days_ago == 1 else f"Expired {days_ago} days ago"



# Words and badge styles for the status of a listing, as the owner sees it.
STATUS_LABELS = {
    "draft": "Draft",
    "published": "Live",
    "paused": "Paused",
    "rented": "Rented",
    "removed": "Removed",
}
STATUS_BADGE_CLASSES = {
    "draft": "badge-muted",
    "published": "badge-success",
    "paused": "badge-warning",
    "rented": "",
    "removed": "badge-muted",
}