import re

from flask import Blueprint, abort, current_app, render_template, request
from mysql.connector import IntegrityError

from app.auth_utils import hash_password, read_verification_token, send_verification_link
from app.db import execute, query

bp = Blueprint("register", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ACCOUNT_TABLES = {"student": "Student", "instructor": "Instructor"}


def validate_registration(form):
    full_name = form.get("full_name", "").strip()
    email = form.get("email", "").strip().lower()
    password = form.get("password", "")
    errors = {}
    if not full_name:
        errors["full_name"] = "Please enter your full name."
    elif len(full_name) > 100:
        errors["full_name"] = "The name can be at most 100 characters long."
    if not EMAIL_RE.match(email) or len(email) > 255:
        errors["email"] = "Please enter a valid e-mail address."
    if len(password) < 8:
        errors["password"] = "The password must be at least 8 characters long."
    elif password != form.get("confirm_password", ""):
        errors["confirm_password"] = "The passwords do not match."
    return full_name, email, password, errors


@bp.route("/register/student", methods=["GET", "POST"])
def register_student():
    if request.method == "GET":
        return render_template("register_student.html", form={}, errors={})

    full_name, email, password, errors = validate_registration(request.form)
    if not errors and query("SELECT 1 FROM Student WHERE email = %s", (email,), one=True):
        errors["email"] = "A student account with this e-mail address already exists."
    if not errors:
        try:
            execute(
                "INSERT INTO Student (full_name, email, password_hash) VALUES (%s, %s, %s)",
                (full_name, email, hash_password(password)),
            )
        except IntegrityError:
            errors["email"] = "A student account with this e-mail address already exists."
    if errors:
        return render_template("register_student.html", form=request.form, errors=errors), 400

    link = send_verification_link("student", email)
    return render_template("check_email.html", email=email, dev_link=link if current_app.debug else None)


@bp.route("/verify/<token>")
def verify_email(token):
    try:
        role, email = read_verification_token(token)
    except ValueError as error:
        return render_template("verify_result.html", status=str(error)), 400
    table = ACCOUNT_TABLES.get(role)
    if table is None:
        abort(400)
    account = query(f"SELECT is_verified FROM {table} WHERE email = %s", (email,), one=True)
    if account is None:
        return render_template("verify_result.html", status="missing"), 404
    if account["is_verified"]:
        return render_template("verify_result.html", status="already", email=email)
    execute(f"UPDATE {table} SET is_verified = TRUE WHERE email = %s", (email,))
    return render_template("verify_result.html", status="verified", email=email)
