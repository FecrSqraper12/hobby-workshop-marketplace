from flask import current_app, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

VERIFY_SALT = "email-verification"
VERIFY_MAX_AGE = 24 * 60 * 60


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
    link = url_for("register.verify_email", token=make_verification_token(role, email), _external=True)
    print(f"[e-mail verification] {email}: {link}", flush=True)
    return link
