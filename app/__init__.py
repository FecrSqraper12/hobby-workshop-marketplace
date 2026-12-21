from flask import Flask, render_template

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

    # Error pages in the site layout instead of the plain browser page. The message passed
    # to abort() (for example "This session is full.") is shown; otherwise a short default.
    error_titles = {
        400: ("Request not accepted", "The form could not be processed. Reload the page and try again."),
        403: ("Access denied", "You do not have permission to open this page."),
        404: ("Page not found", "This page does not exist or is no longer available."),
        405: ("Not allowed", "This action is not available here."),
        409: ("Not possible", "This action is not possible right now."),
    }

    def render_error(error):
        title, default = error_titles[error.code]
        message = error.description if "description" in vars(error) else default
        return render_template("error.html", code=error.code, title=title, message=message), error.code

    for code in error_titles:
        app.register_error_handler(code, render_error)

    return app
