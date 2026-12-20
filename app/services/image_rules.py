"""The rules about listing photos: which rooms need a photo, and the size limits.

Pure Python: nothing here needs the database or the web framework.
"""

IMAGE_CATEGORIES = (
    "room",
    "bedroom_1",
    "bedroom_2",
    "bedroom_3",
    "hall",
    "kitchen",
    "bathroom",
    "balcony",
    "exterior",
    "other",
)
IMAGE_CATEGORY_LABELS = {
    "room": "Room",
    "bedroom_1": "Bedroom 1",
    "bedroom_2": "Bedroom 2",
    "bedroom_3": "Bedroom 3",
    "hall": "Hall or living room",
    "kitchen": "Kitchen",
    "bathroom": "Bathroom",
    "balcony": "Balcony",
    "exterior": "Building outside",
    "other": "Other",
}
OPTIONAL_CATEGORIES = ("balcony", "exterior", "other")

MAX_IMAGES_PER_LISTING = 15
ALLOWED_IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB per photo, before we compress it

_BEDROOMS = {"1BHK": 1, "2BHK": 2, "3BHK": 3}


def required_categories(property_type, kitchen_available=None):
    """The photos a listing needs before it can go live: one for each room the home has.

    A 1RK is one room and a bathroom, plus a kitchen photo only if it has a kitchen.
    Until the home type is chosen nothing can be said, so the list is empty.
    """
    if property_type == "1RK":
        needed = ["room", "bathroom"]
        if kitchen_available is True:
            needed.append("kitchen")
        return needed
    bedrooms = _BEDROOMS.get(property_type)
    if bedrooms is None:
        return []
    return [f"bedroom_{number}" for number in range(1, bedrooms + 1)] + ["hall", "kitchen", "bathroom"]


def allowed_categories(property_type, kitchen_available=None):
    """The categories an owner can choose for a photo of this home (required ones, then the optional ones)."""
    required = required_categories(property_type, kitchen_available)
    if not required:
        return []
    return required + list(OPTIONAL_CATEGORIES)


def missing_categories(property_type, kitchen_available, present_categories):
    """The required categories that do not have a photo yet, in the usual order."""
    present = set(present_categories)
    return [name for name in required_categories(property_type, kitchen_available) if name not in present]


def category_words(categories):
    """['bedroom_1', 'hall'] -> 'Bedroom 1, Hall or living room'."""
    return ", ".join(IMAGE_CATEGORY_LABELS[name] for name in categories)