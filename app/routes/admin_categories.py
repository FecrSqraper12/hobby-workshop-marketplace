"""Admin: manage workshop categories (#21, FR-04).

These routes are added to the admin blueprint (app/routes/admin.py) in their own module,
like app/routes/admin_user_bans.py. The SQL follows sql/crud/category.sql:
- Category names are unique (uq_category_name); a duplicate name is reported on the form.
- A category that workshops still use cannot be deleted (fk_workshop_category is
  ON DELETE RESTRICT), so the page offers Delete only for unused categories.
"""
from flask import abort, flash, redirect, render_template, request, url_for
from mysql.connector import IntegrityError

from app.auth_utils import role_required
from app.db import execute, query
from app.routes.admin import bp

NAME_MAX_LENGTH = 50          # Category.name is VARCHAR(50)
DESCRIPTION_MAX_LENGTH = 255  # Category.description is VARCHAR(255)

# READ: every category with the number of workshops that use it.
CATEGORIES_SQL = """
    SELECT c.category_id, c.name, c.description,
           (SELECT COUNT(*) FROM Workshop w WHERE w.category_id = c.category_id) AS workshop_count
    FROM Category c
    ORDER BY c.name
"""

CATEGORY_SQL = """
    SELECT c.category_id, c.name, c.description,
           (SELECT COUNT(*) FROM Workshop w WHERE w.category_id = c.category_id) AS workshop_count
    FROM Category c
    WHERE c.category_id = %s
"""

# Another category with the same name (names compare case-insensitively in MySQL).
DUPLICATE_SQL = "SELECT 1 FROM Category WHERE name = %s AND category_id <> %s"

INSERT_SQL = "INSERT INTO Category (name, description) VALUES (%s, %s)"
UPDATE_SQL = "UPDATE Category SET name = %s, description = %s WHERE category_id = %s"
# DELETE only when no workshop uses the category; the foreign key would refuse it anyway.
DELETE_SQL = """
    DELETE FROM Category
    WHERE category_id = %s
      AND NOT EXISTS (SELECT 1 FROM Workshop w WHERE w.category_id = Category.category_id)
"""

DUPLICATE_MESSAGE = "A category with this name already exists."


def validate_category(form, category_id=0):
    """Return (values, errors) for the category form (NFR-04)."""
    values = {
        "name": " ".join(form.get("name", "").split()),
        "description": " ".join(form.get("description", "").split()),
    }
    errors = {}
    if not values["name"]:
        errors["name"] = "Enter a category name."
    elif len(values["name"]) > NAME_MAX_LENGTH:
        errors["name"] = f"Use at most {NAME_MAX_LENGTH} characters."
    elif query(DUPLICATE_SQL, (values["name"], category_id), one=True):
        errors["name"] = DUPLICATE_MESSAGE
    if len(values["description"]) > DESCRIPTION_MAX_LENGTH:
        errors["description"] = f"Use at most {DESCRIPTION_MAX_LENGTH} characters."
    return values, errors


def _render_list(values=None, errors=None, status=200):
    return render_template(
        "admin/categories.html",
        categories=query(CATEGORIES_SQL),
        values=values or {"name": "", "description": ""},
        errors=errors or {},
        name_max=NAME_MAX_LENGTH,
        description_max=DESCRIPTION_MAX_LENGTH,
    ), status


def _load_or_404(category_id):
    category = query(CATEGORY_SQL, (category_id,), one=True)
    if category is None:
        abort(404)
    return category


@bp.get("/categories")
@role_required("admin")
def categories():
    return _render_list()


@bp.post("/categories")
@role_required("admin")
def create_category():
    values, errors = validate_category(request.form)
    if not errors:
        try:
            execute(INSERT_SQL, (values["name"], values["description"] or None))
        except IntegrityError:  # the same name was added at the same moment
            errors["name"] = DUPLICATE_MESSAGE
    if errors:
        return _render_list(values, errors, 400)
    flash(f"Category '{values['name']}' was added.", "success")
    return redirect(url_for("admin.categories"))


@bp.route("/categories/<int:category_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_category(category_id):
    category = _load_or_404(category_id)
    if request.method == "GET":
        values = {"name": category["name"], "description": category["description"] or ""}
        return render_template("admin/category_form.html", category=category, values=values,
                               errors={}, name_max=NAME_MAX_LENGTH,
                               description_max=DESCRIPTION_MAX_LENGTH)

    values, errors = validate_category(request.form, category_id)
    if not errors:
        try:
            execute(UPDATE_SQL, (values["name"], values["description"] or None, category_id))
        except IntegrityError:
            errors["name"] = DUPLICATE_MESSAGE
    if errors:
        return render_template("admin/category_form.html", category=category, values=values,
                               errors=errors, name_max=NAME_MAX_LENGTH,
                               description_max=DESCRIPTION_MAX_LENGTH), 400
    flash(f"Category '{values['name']}' was updated.", "success")
    return redirect(url_for("admin.categories"))


@bp.post("/categories/<int:category_id>/delete")
@role_required("admin")
def delete_category(category_id):
    category = _load_or_404(category_id)
    if category["workshop_count"]:
        flash(f"'{category['name']}' is used by {category['workshop_count']} workshop(s) and cannot be deleted.", "error")
        return redirect(url_for("admin.categories"))
    try:
        execute(DELETE_SQL, (category_id,))
    except IntegrityError:  # a workshop was added to it at the same moment
        flash(f"'{category['name']}' is used by a workshop and cannot be deleted.", "error")
        return redirect(url_for("admin.categories"))
    flash(f"Category '{category['name']}' was deleted.", "info")
    return redirect(url_for("admin.categories"))
