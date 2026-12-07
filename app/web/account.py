"""Pages about the person's own account: details, becoming an owner, changing the phone number."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import limiter
from app.models import User
from app.services import owner_service
from app.services.phone import display_phone, normalise_phone
from app.services.validation import ValidationError
from app.web import rate_limits
from app.web.permissions import owner_required

account_bp = Blueprint("account", __name__)

ROLE_LABELS = {"seeker": "Looking for a home", "owner": "Owner", "admin": "Administrator"}


def _show_account(errors=None, phone_value="", status=200):
    return (
        render_template(
            "account/account.html",
            errors=errors or {},
            phone_value=phone_value,
            phone_display=display_phone(current_user.whatsapp_e164),
            role_label=ROLE_LABELS.get(current_user.role, current_user.role),
        ),
        status,
    )


@account_bp.get("/account")
@login_required
def account():
    return _show_account()


@account_bp.route("/become-owner", methods=["GET", "POST"])
@login_required
def become_owner():
    user = current_user._get_current_object()

    if user.role == User.ROLE_ADMIN:
        abort(403)
    if user.role == User.ROLE_OWNER:
        flash("You are already an owner.", "info")
        return redirect(url_for("account.account"))

    if request.method == "GET":
        return render_template("account/become_owner.html", errors={}, phone="", consent=False)

    phone = request.form.get("phone", "")
    consent = request.form.get("consent") == "yes"

    if not consent:
        # Show every problem at once, so the person fixes them in one go.
        errors = {"consent": "Please tick the box to continue."}
        number, problem = normalise_phone(phone)
        if problem or number is None:
            errors["phone"] = problem or "Please enter your phone number."
        return render_template("account/become_owner.html", errors=errors, phone=phone, consent=False), 400

    try:
        owner_service.become_owner(user, phone)
    except ValidationError as error:
        return render_template("account/become_owner.html", errors=error.errors, phone=phone, consent=True), 400
    except owner_service.OnboardingError as error:
        flash(error.message, "warning")
        return redirect(url_for("account.account"))

    flash("You can now list homes. Your phone number is saved.", "success")
    return redirect(url_for("account.account"))


@account_bp.post("/account/phone")
@limiter.limit(
    rate_limits.CHANGE_PHONE_PER_USER,
    key_func=rate_limits.logged_in_user_key,
    deduct_when=rate_limits.only_refused_forms,
    scope="change-phone-by-user",
)
@owner_required
def change_phone():
    user = current_user._get_current_object()
    phone = request.form.get("phone", "")
    try:
        owner_service.change_phone(user, phone, request.form.get("password", ""))
    except ValidationError as error:
        # The password is never sent back to the page.
        return _show_account(errors=error.errors, phone_value=phone, status=400)

    flash("Your phone number was updated.", "success")
    return redirect(url_for("account.account"))