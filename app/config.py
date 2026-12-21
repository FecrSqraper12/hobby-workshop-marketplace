import os

from dotenv import load_dotenv

load_dotenv()

# NFR-07: the app can run on the primary database or on the separate backup database
# (the db_backup service in docker-compose.yml). DB_TARGET=backup in .env switches it;
# scripts/backup_db.py keeps the backup an exact copy of the primary.
DB_TARGETS = ("primary", "backup")


def database_settings(target):
    """Connection settings of the primary or the backup database."""
    if target not in DB_TARGETS:
        raise ValueError(f"DB_TARGET must be one of {', '.join(DB_TARGETS)}, not {target!r}")
    primary = {
        "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "database": os.getenv("MYSQL_DATABASE", "hobby_workshop"),
        "user": os.getenv("MYSQL_USER", "hwm_user"),
        "password": os.getenv("MYSQL_PASSWORD", "hwm_password"),
    }
    if target == "primary":
        return primary
    # The backup server uses the same database name and account unless .env says otherwise.
    return {
        "host": os.getenv("BACKUP_MYSQL_HOST", "127.0.0.1"),
        "port": int(os.getenv("BACKUP_MYSQL_PORT", "3308")),
        "database": os.getenv("BACKUP_MYSQL_DATABASE", primary["database"]),
        "user": os.getenv("BACKUP_MYSQL_USER", primary["user"]),
        "password": os.getenv("BACKUP_MYSQL_PASSWORD", primary["password"]),
    }


class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")

    DB_TARGET = os.getenv("DB_TARGET", "primary").strip().lower()
    _db = database_settings(DB_TARGET)

    MYSQL_HOST = _db["host"]
    MYSQL_PORT = _db["port"]
    MYSQL_DATABASE = _db["database"]
    MYSQL_USER = _db["user"]
    MYSQL_PASSWORD = _db["password"]
