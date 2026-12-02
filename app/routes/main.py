from flask import Blueprint, jsonify, render_template

from app.db import query

bp = Blueprint("main", __name__)


def table_counts():
    tables = query(
        "SELECT TABLE_NAME AS name FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME"
    )
    # Table names come from information_schema, not from user input.
    return [
        {"name": t["name"], "rows": query(f"SELECT COUNT(*) AS n FROM `{t['name']}`", one=True)["n"]}
        for t in tables
    ]


@bp.route("/")
def index():
    version = query("SELECT VERSION() AS version", one=True)["version"]
    return render_template("index.html", version=version, tables=table_counts())


@bp.route("/health")
def health():
    version = query("SELECT VERSION() AS version", one=True)["version"]
    return jsonify(status="ok", database="connected", mysql_version=version)
