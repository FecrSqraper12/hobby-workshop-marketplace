import re

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from mysql.connector import IntegrityError

from app.auth_utils import (
    JWT_COOKIE_NAME,
    JWT_EXPIRES_HOURS,
    ROLE_TABLES,
    check_password,
    has_active_user_ban,
    hash_password,
    make_jwt,
    read_verification_token,
    send_verification_link,
)
from app.db import execute, query

bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ACCOUNT_TABLES = {"student": "Student", "instructor": "Instructor"}
PUBLIC_LOGIN_ROLES = ("student", "instructor")


def _safe_next_url(target):
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("main.index")


def _issue_login_response(account, role, next_url):
    token = make_jwt(account["id"], role, account["full_name"])
    response = make_response(redirect(_safe_next_url(next_url)))
    response.set_cookie(
        JWT_COOKIE_NAME,
        token,
        max_age=JWT_EXPIRES_HOURS * 3600,
        httponly=True,
        samesite="Lax",
        secure=not current_app.debug,
    )
    flash(f"Welcome back, {account['full_name']}.", "success")
    return response


def validate_registration(form):
    role = form.get("role", "student")
    full_name = form.get("full_name", "").strip()
    email = form.get("email", "").strip().lower()
    password = form.get("password", "")
    errors = {}
    if role not in ACCOUNT_TABLES:
        errors["role"] = "Choose a valid account type."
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
    return role, full_name, email, password, errors


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("main.index"))

    next_url = request.args.get("next") or request.form.get("next", "")
    if request.method == "GET":
        default_role = request.args.get("role", "student")
        if default_role not in PUBLIC_LOGIN_ROLES:
            default_role = "student"
        return render_template("auth/login.html", form={"role": default_role}, errors={}, next_url=next_url)

    role = request.form.get("role", "student")
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    errors = {}

    if role not in PUBLIC_LOGIN_ROLES:
        errors["role"] = "Choose Student or Instructor."
    if not email:
        errors["email"] = "Enter your e-mail address."
    if not password:
        errors["password"] = "Enter your password."

    account = None
    if not errors:
        table, id_col = ROLE_TABLES[role]
        account = query(
            f"SELECT {id_col} AS id, full_name, email, password_hash, is_verified FROM {table} WHERE email = %s",
            (email,),
            one=True,
        )
        if not account or not check_password(account["password_hash"], password):
            errors["form"] = "Invalid e-mail address or password."
        elif not account["is_verified"]:
            errors["form"] = "Please verify your e-mail address before logging in."
        elif has_active_user_ban(role, account["id"]):
            errors["form"] = "This account is currently banned and cannot log in."

    if errors:
        return render_template(
            "auth/login.html",
            form={"role": role, "email": email},
            errors=errors,
            next_url=next_url,
        ), 400

    return _issue_login_response(account, role, next_url)


@bp.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if g.user is not None:
        return redirect(url_for("main.index"))

    next_url = request.args.get("next") or request.form.get("next", "")
    if request.method == "GET":
        return render_template("auth/admin_login.html", form={}, errors={}, next_url=next_url)

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    errors = {}

    if not email:
        errors["email"] = "Enter your e-mail address."
    if not password:
        errors["password"] = "Enter your password."

    account = None
    if not errors:
        account = query(
            "SELECT admin_id AS id, full_name, email, password_hash FROM Admin WHERE email = %s",
            (email,),
            one=True,
        )
        if not account or not check_password(account["password_hash"], password):
            errors["form"] = "Invalid administrator credentials."

    if errors:
        return render_template(
            "auth/admin_login.html",
            form={"email": email},
            errors=errors,
            next_url=next_url,
        ), 400

    return _issue_login_response(account, "admin", next_url)


@bp.post("/logout")
def logout():
    response = make_response(redirect(url_for("main.index")))
    response.delete_cookie(JWT_COOKIE_NAME)
    flash("You have been logged out.", "info")
    return response


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        default_role = request.args.get("role", "student")
        if default_role not in ACCOUNT_TABLES:
            default_role = "student"
        return render_template("auth/register.html", form={"role": default_role}, errors={})

    role, full_name, email, password, errors = validate_registration(request.form)
    table = ACCOUNT_TABLES.get(role)
    if not errors and query(f"SELECT 1 FROM {table} WHERE email = %s", (email,), one=True):
        errors["email"] = "An account with this e-mail address already exists."
    if not errors:
        try:
            execute(
                f"INSERT INTO {table} (full_name, email, password_hash) VALUES (%s, %s, %s)",
                (full_name, email, hash_password(password)),
            )
        except IntegrityError:
            errors["email"] = "An account with this e-mail address already exists."
    if errors:
        return render_template("auth/register.html", form=request.form, errors=errors), 400

    link = send_verification_link(role, email)
    session["verify_email"] = email
    session["verify_link"] = link if current_app.debug else None
    if role == "instructor":
        flash("Your instructor account was created. Verify your e-mail; an admin will review your application.", "success")
    else:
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
