from contextlib import contextmanager

import mysql.connector
from flask import current_app, g

from app.config import Config


def connect(config=Config):
    """Open a new MySQL connection."""
    return mysql.connector.connect(
        host=config.MYSQL_HOST,
        port=config.MYSQL_PORT,
        user=config.MYSQL_USER,
        password=config.MYSQL_PASSWORD,
        database=config.MYSQL_DATABASE,
        autocommit=False,
    )


def get_db():
    """Return the connection for the current request, opening it on first use."""
    if "db" not in g:
        g.db = connect(current_app.config_obj)
    return g.db


def close_db(exc=None):
    """Close the request's connection; roll back if the request failed."""
    db = g.pop("db", None)
    if db is not None:
        if exc is not None:
            db.rollback()
        db.close()


def query(sql, params=(), one=False):
    """Run a SELECT and return a list of dicts (or a single dict / None if one=True)."""
    cur = get_db().cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        rows = cur.fetchall()
    finally:
        cur.close()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql, params=()):
    """Run an INSERT / UPDATE / DELETE, commit it and return lastrowid."""
    db = get_db()
    cur = db.cursor()
    try:
        cur.execute(sql, params)
        db.commit()
        return cur.lastrowid
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()


@contextmanager
def transaction():
    """Run a request's multi-statement write atomically."""
    db = get_db()
    if db.in_transaction:
        # Authentication may have opened a read transaction before the view runs.
        db.rollback()
    db.start_transaction(isolation_level="READ COMMITTED")
    try:
        with db.cursor(dictionary=True, buffered=True) as cur:
            yield cur
        db.commit()
    except Exception:
        db.rollback()
        raise


def init_app(app):
    app.teardown_appcontext(close_db)
