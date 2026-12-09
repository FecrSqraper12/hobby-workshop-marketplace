from flask import Flask

from app import db
from app.config import Config


def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)
    app.config_obj = config
    db.init_app(app)

    # Blueprints
    from app.routes.main import bp as main_bp
    app.register_blueprint(main_bp)
    from app.routes.register import bp as register_bp
    app.register_blueprint(register_bp)

    return app
