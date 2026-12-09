import re

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for
from mysql.connector import IntegrityError

from app.auth_utils import hash_password, read_verification_token, send_verification_link
from app.db import execute, query

bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ACCOUNT_TABLES = {"student": "Student", "instructor": "Instructor"}


def validate_registration(form):
    full_name = form.get("full_name", "").strip()
    email = form.get("email", "").strip().lower()
    password = form.get("password", "")
    errors = {}
    if not full_name:
        errors["full_name"] = "Enter your full name."
    elif len(full_name) > 100:
        errors["full_name"] = "Use at most 100 characters."
    if not EMAIL_RE.match(email) or len(email) > 255:
        errors["email"] = "Enter a valid e-mail address."
    if len(password) < 8:
        errors["password"] = "Use at least 8 characters."
    elif password != form.get("confirm_password", ""):
        errors["confirm_password"] = "The passwords do not match."
    return full_name, email, password, errors


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("auth/register.html", form={}, errors={})

    full_name, email, password, errors = validate_registration(request.form)
    if not errors and query("SELECT 1 FROM Student WHERE email = %s", (email,), one=True):
        errors["email"] = "An account with this e-mail address already exists."
    if not errors:
        try:
            execute(
                "INSERT INTO Student (full_name, email, password_hash) VALUES (%s, %s, %s)",
                (full_name, email, hash_password(password)),
            )
        except IntegrityError:
            errors["email"] = "An account with this e-mail address already exists."
    if errors:
        return render_template("auth/register.html", form=request.form, errors=errors), 400

    link = send_verification_link("student", email)
    session["verify_email"] = email
    session["verify_link"] = link if current_app.debug else None
    flash("Your account was created.", "success")
    return redirect(url_for("auth.check_email"))


@bp.get("/register/check-email")
def check_email():
    email = session.get("verify_email")
    if not email:
        return redirect(url_for("auth.register"))
    return render_template("auth/check_email.html", email=email, dev_link=session.get("verify_link"))


@bp.get("/verify/<token>")
def verify_email(token):
    try:
        role, email = read_verification_token(token)
    except ValueError as error:
        return render_template("auth/verify_result.html", status=str(error)), 400
    table = ACCOUNT_TABLES.get(role)
    if table is None:
        abort(400)
    account = query(f"SELECT is_verified FROM {table} WHERE email = %s", (email,), one=True)
    if account is None:
        return render_template("auth/verify_result.html", status="missing"), 404
    if account["is_verified"]:
        return render_template("auth/verify_result.html", status="already", email=email)
    execute(f"UPDATE {table} SET is_verified = TRUE WHERE email = %s", (email,))
    session.pop("verify_email", None)
    session.pop("verify_link", None)
    return render_template("auth/verify_result.html", status="verified", email=email)
