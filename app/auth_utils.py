from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import abort, current_app, flash, g, redirect, request, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import query

VERIFY_SALT = "email-verification"
VERIFY_MAX_AGE = 24 * 60 * 60

JWT_ALGORITHM = "HS256"
JWT_COOKIE_NAME = "access_token"
JWT_EXPIRES_HOURS = 24

ROLE_TABLES = {
    "student": ("Student", "student_id"),
    "instructor": ("Instructor", "instructor_id"),
    "admin": ("Admin", "admin_id"),
}


def hash_password(password):
    return generate_password_hash(password)


def check_password(password_hash, password):
    return check_password_hash(password_hash, password)


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=VERIFY_SALT)


def make_verification_token(role, email):
    return _serializer().dumps({"role": role, "email": email})


def read_verification_token(token):
    try:
        data = _serializer().loads(token, max_age=VERIFY_MAX_AGE)
    except SignatureExpired:
        raise ValueError("expired")
    except BadSignature:
        raise ValueError("invalid")
    return data["role"], data["email"]


def send_verification_link(role, email):
    link = url_for("auth.verify_email", token=make_verification_token(role, email), _external=True)
    print(f"[e-mail verification] {email}: {link}", flush=True)
    return link


def make_jwt(user_id, role, full_name):
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "uid": int(user_id),
        "role": role,
        "full_name": full_name,
        "iat": now,
        "exp": now + timedelta(hours=JWT_EXPIRES_HOURS),
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm=JWT_ALGORITHM)


def read_jwt(token):
    try:
        return jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def has_active_user_ban(role, user_id):
    if role == "student":
        row = query(
            "SELECT 1 FROM UserBan WHERE student_id = %s AND lifted_at IS NULL LIMIT 1",
            (user_id,),
            one=True,
        )
        return row is not None
    if role == "instructor":
        row = query(
            "SELECT 1 FROM UserBan WHERE instructor_id = %s AND lifted_at IS NULL LIMIT 1",
            (user_id,),
            one=True,
        )
        return row is not None
    return False


def _extract_token():
    token = request.cookies.get(JWT_COOKIE_NAME)
    if token:
        return token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return None


def load_current_user():
    g.user = None
    token = _extract_token()
    if not token:
        return
    payload = read_jwt(token)
    if not payload:
        return

    role = payload.get("role")
    user_id = payload.get("uid")
    meta = ROLE_TABLES.get(role)
    if not meta or user_id is None:
        return

    table, id_col = meta
    if role == "instructor":
        row = query(
            f"SELECT {id_col} AS id, full_name, email, approval_status FROM {table} WHERE {id_col} = %s",
            (user_id,),
            one=True,
        )
    else:
        row = query(
            f"SELECT {id_col} AS id, full_name, email FROM {table} WHERE {id_col} = %s",
            (user_id,),
            one=True,
        )
    if not row or has_active_user_ban(role, user_id):
        return

    user = {
        "id": row["id"],
        "role": role,
        "full_name": row["full_name"],
        "email": row["email"],
    }
    if role == "instructor":
        user["approval_status"] = row["approval_status"]
    g.user = user


def init_app(app):
    app.before_request(load_current_user)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
            if g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator
