from flask import Flask

from app import auth_utils, db, ui
from app.config import Config


def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)
    app.config_obj = config
    db.init_app(app)
    auth_utils.init_app(app)
    ui.init_app(app)

    # Blueprints
    from app.routes.main import bp as main_bp
    app.register_blueprint(main_bp)
    from app.routes.reviews import bp as reviews_bp
    app.register_blueprint(reviews_bp)
    from app.routes.styleguide import bp as styleguide_bp
    app.register_blueprint(styleguide_bp)
    from app.routes.auth import bp as auth_bp
    app.register_blueprint(auth_bp)
    from app.routes.admin import bp as admin_bp
    from app.routes import admin_categories  # noqa: F401  (adds /admin/categories to admin_bp)
    from app.routes import admin_user_bans  # noqa: F401  (adds /admin/user-bans to admin_bp)
    from app.routes import admin_workshop_bans  # noqa: F401  (adds /admin/workshop-bans to admin_bp)
    from app.routes import admin_moderation_log  # noqa: F401  (adds /admin/moderation-log to admin_bp)
    app.register_blueprint(admin_bp)
    from app.routes.instructor import bp as instructor_bp
    app.register_blueprint(instructor_bp)
    from app.routes.student import bp as student_bp
    from app.routes import wishlist  # noqa: F401  (adds the wishlist pages to student_bp)
    from app.routes import payment  # noqa: F401  (adds checkout, receipt and payments to student_bp)
    app.register_blueprint(student_bp)

    return app
