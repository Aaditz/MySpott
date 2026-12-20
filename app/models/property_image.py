"""A photo of a listing.

The picture files live in image storage (app/storage); this table keeps what we know about them.
"""

from app.extensions import db
from app.models.user import utc_now
from app.services import image_rules as rules


def _quoted(values):
    return ", ".join(f"'{value}'" for value in values)


class PropertyImage(db.Model):
    __tablename__ = "property_images"

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(
        db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category = db.Column(db.String(12), nullable=False)  # which room it shows

    storage_key = db.Column(db.String(200), nullable=False, unique=True)  # the picture file
    thumbnail_key = db.Column(db.String(200), nullable=False, unique=True)  # the small version
    mime_type = db.Column(db.String(20), nullable=False)
    size_bytes = db.Column(db.Integer, nullable=False)
    width = db.Column(db.Integer, nullable=False)
    height = db.Column(db.Integer, nullable=False)

    # A short fingerprint of how the picture looks: the same picture twice gets the same one.
    perceptual_hash = db.Column(db.String(16), nullable=False)
    quality_score = db.Column(db.Float)  # how sharp it is, from the upload checks
    position = db.Column(db.Integer, nullable=False, default=0)  # order within the listing
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    listing = db.relationship(
        "Property",
        backref=db.backref(
            "images",
            cascade="all, delete-orphan",
            passive_deletes=True,
            order_by="PropertyImage.position, PropertyImage.id",
        ),
    )

    __table_args__ = (
        db.CheckConstraint(f"category IN ({_quoted(rules.IMAGE_CATEGORIES)})", name="category_valid"),
        db.CheckConstraint(f"mime_type IN ({_quoted(rules.ALLOWED_IMAGE_TYPES)})", name="mime_type_valid"),
        db.CheckConstraint("size_bytes > 0", name="size_positive"),
        db.CheckConstraint("width > 0 AND height > 0", name="dimensions_positive"),
        db.CheckConstraint("char_length(perceptual_hash) = 16", name="hash_length"),
        db.CheckConstraint("position >= 0", name="position_not_negative"),
        # The same picture cannot be added twice to one listing.
        db.UniqueConstraint("property_id", "perceptual_hash"),
    )

    def __repr__(self):
        return f"<PropertyImage id={self.id}>"