"""The owner's pages: the "My listings" dashboard, the listing form and the action buttons."""

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import limiter
from app.services import listing_options as options
from app.services import listing_service
from app.services.listing_service import ListingActionError, ListingNotFound
from app.services.validation import ValidationError
from app.web import rate_limits
from app.web.permissions import owner_required

owner_bp = Blueprint("owner", __name__, url_prefix="/owner")

BILL_CHOICES = [("included", "Included in the rent"), ("separate", "Paid separately by the tenant")]
KITCHEN_CHOICES = [("integrated", "Integrated into the room"), ("separate", "A separate kitchen")]


def _owner():
    return current_user._get_current_object()


def form_values_from_listing(listing):
    """The listing's details as the plain text a form shows (blank when not filled in)."""
    values = {}
    for name in options.FIELD_LABELS:
        value = getattr(listing, name)
        if value is None:
            values[name] = ""
        elif name == "kitchen_available":
            values[name] = "yes" if value else "no"
        elif name == "available_from":
            values[name] = value.isoformat()
        else:
            values[name] = str(value)
    return values


def _owned_or_404(listing_id):
    try:
        return listing_service.get_owned_listing(_owner(), listing_id)
    except ListingNotFound:
        abort(404)


def _show_form(listing, values, errors, status=200, notice=None):
    problems = []
    if listing is not None and listing.status != "published":
        problems = listing_service.publish_problems(_owner(), listing)
    return (
        render_template(
            "owner/listing_form.html",
            listing=listing,
            values=values,
            errors=errors,
            notice=notice,
            problems=problems,
            type_choices=[(code, options.PROPERTY_TYPE_LABELS[code]) for code in options.PROPERTY_TYPES],
            bill_choices=BILL_CHOICES,
            kitchen_choices=KITCHEN_CHOICES,
        ),
        status,
    )


# --------------------------------------------------------------------- dashboard

@owner_bp.get("/listings")
@owner_required
def listings():
    owner = _owner()
    items = listing_service.list_owner_listings(owner)
    return render_template(
        "owner/listings.html",
        listings=items,
        live_count=sum(1 for item in items if item.status == "published"),
        limit=current_app.config["MAX_PUBLISHED_LISTINGS_PER_OWNER"],
    )


# ------------------------------------------------------------------ new and edit

@owner_bp.route("/listings/new", methods=["GET", "POST"])
@limiter.limit(
    rate_limits.CREATE_LISTING_PER_USER,
    methods=["POST"],
    key_func=rate_limits.logged_in_user_key,
    scope="create-listing-by-user",
)
@owner_required
def new_listing():
    if request.method == "GET":
        return _show_form(None, {}, {})

    try:
        listing = listing_service.create_draft(_owner(), request.form)
    except ValidationError as error:
        return _show_form(None, request.form.to_dict(), error.errors, status=400)

    flash("Draft saved. Fill in anything that is missing, then publish when you are ready.", "success")
    return redirect(url_for("owner.edit_listing", listing_id=listing.id))


@owner_bp.route("/listings/<int:listing_id>/edit", methods=["GET", "POST"])
@owner_required
def edit_listing(listing_id):
    listing = _owned_or_404(listing_id)

    if request.method == "GET":
        return _show_form(listing, form_values_from_listing(listing), {})

    try:
        listing_service.update_listing(_owner(), listing_id, request.form)
    except ValidationError as error:
        return _show_form(listing, request.form.to_dict(), error.errors, status=400)
    except ListingActionError as error:
        return _show_form(listing, request.form.to_dict(), {}, status=400, notice=error.message)

    flash("Your changes are saved.", "success")
    return redirect(url_for("owner.edit_listing", listing_id=listing_id))


# ------------------------------------------------------------------- the buttons

ACTIONS = {
    "publish": (listing_service.publish, "Your listing is live."),
    "pause": (listing_service.pause, "Listing paused. It stays hidden until you resume it."),
    "resume": (listing_service.resume, "Your listing is live again."),
    "rented": (listing_service.mark_rented, "Marked as rented. Congratulations!"),
    "renew": (listing_service.renew, "Renewed. Your listing's time starts again from today."),
}


@owner_bp.post("/listings/<int:listing_id>/<action>")
@owner_required
def run_action(listing_id, action):
    if action not in ACTIONS:
        abort(404)
    do_it, success_message = ACTIONS[action]
    try:
        do_it(_owner(), listing_id)
    except ListingNotFound:
        abort(404)
    except ListingActionError as error:
        flash(error.message, "warning")
    else:
        flash(success_message, "success")
    return redirect(url_for("owner.listings"))


@owner_bp.post("/listings/<int:listing_id>/remove")
@owner_required
def remove_listing(listing_id):
    try:
        outcome = listing_service.remove(_owner(), listing_id)
    except ListingNotFound:
        abort(404)
    flash("Draft deleted." if outcome == "deleted" else "Listing removed.", "success")
    return redirect(url_for("owner.listings"))