import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")

    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "hobby_workshop")
    MYSQL_USER = os.getenv("MYSQL_USER", "hwm_user")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "hwm_password")
