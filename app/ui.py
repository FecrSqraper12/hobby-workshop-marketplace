"""Kindling UI helpers: Jinja filters, the signed-in user, navigation and the icon font.

Everything a template needs that is not page data lives here, so pages stay thin.
See docs/ui.md for how templates, macros and these helpers fit together.
"""
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import quote

from flask import g, request, url_for
from werkzeug.routing import BuildError

# Category name -> tile colour (kd-tone-*). Unknown categories fall back to slate.
CATEGORY_TONES = {
    "Pottery": "violet", "Cooking": "violet", "Candle Making": "violet",
    "Music": "indigo", "Calligraphy": "indigo",
    "Gardening": "teal", "Knitting": "teal",
    "Woodworking": "amber", "Jewelry Making": "amber",
    "Dance": "rose", "Painting": "rose",
    "Photography": "slate",
}

# Material Symbols Rounded names used by the templates. The icon font is downloaded with
# only these glyphs, so an icon that is not listed here shows as plain text: add it here.
ICON_NAMES = {
    "account_balance", "add", "arrow_back", "block", "calendar_month", "check", "check_circle",
    "chevron_right", "close", "credit_card", "delete", "edit", "error", "event_repeat",
    "favorite", "group", "info", "location_on", "logout", "menu", "payments", "person",
    "reviews", "schedule", "search", "search_off", "sort", "star", "star_half", "storefront",
}

# Header links per role: (key, label, endpoint). A link is shown only once its endpoint
# exists, so pages appear in the menu as soon as their blueprint is registered.
# Name new routes with these endpoints (or change them here, in one place).
NAV_LINKS = {
    None: [("catalog", "Workshops", "main.catalog")],
    "student": [
        ("catalog", "Workshops", "main.catalog"),
        ("enrollments", "My enrollments", "student.enrollments"),
        ("wishlist", "Wishlist", "student.wishlist"),
        ("payments", "Payments", "student.payments"),
    ],
    "instructor": [
        ("catalog", "Workshops", "main.catalog"),
        ("workshops", "My workshops", "instructor.workshops"),
    ],
    "admin": [
        ("catalog", "Workshops", "main.catalog"),
        ("admin", "Admin", "admin.approvals"),
    ],
}

# Tabs of the admin area, in order: (key, label, endpoint).
ADMIN_TABS = [
    ("approvals", "Approvals", "admin.approvals"),
    ("categories", "Categories", "admin.categories"),
    ("user_bans", "User bans", "admin.user_bans"),
    ("workshop_bans", "Workshop bans", "admin.workshop_bans"),
    ("moderation_log", "Moderation log", "admin.moderation_log"),
]


def safe_url(endpoint, **values):
    """url_for() that returns None instead of raising when the endpoint is not registered yet."""
    try:
        return url_for(endpoint, **values)
    except BuildError:
        return None


def current_user():
    """The signed-in user as {"id", "role", "full_name"}, or None for a guest.

    Login (#19) decides how a user is remembered (JWT cookie, session, ...). It only has to
    put that dict on g.user in a before_request handler; the header and pages read it here.
    """
    return getattr(g, "user", None)


def build_links(items, active=None):
    """Turn (key, label, endpoint) tuples into links whose endpoint exists."""
    links = []
    for key, label, endpoint in items:
        href = safe_url(endpoint)
        if href:
            # Same endpoint, or the same URL (a POST that re-renders the page, e.g. a form error).
            current = key == active or request.endpoint == endpoint or request.path == href
            links.append({"key": key, "label": label, "href": href, "current": current})
    return links


# ---------- Jinja filters ----------

def lira(value):
    """1250 -> '₺1,250' (whole lira, thousands comma)."""
    if value is None:
        return ""
    return "₺{:,.0f}".format(Decimal(value))


def day_month(value):
    """date(2026, 12, 30) -> '30 Dec'."""
    if not isinstance(value, (date, datetime)):
        return value or ""
    return f"{value.day} {value:%b}"


def full_date(value):
    """date(2026, 12, 30) -> '30 Dec 2026'."""
    if not isinstance(value, (date, datetime)):
        return value or ""
    return f"{value.day} {value:%b %Y}"


def date_range(start, end):
    """Two dates -> '30 Dec – 25 Feb 2027', or '4 Sep – 2 Dec 2026' within one year."""
    if start.year == end.year:
        return f"{day_month(start)} – {full_date(end)}"
    return f"{full_date(start)} – {full_date(end)}"


def tone(category):
    """Category name -> tile colour suffix for kd-tone-*."""
    return CATEGORY_TONES.get(category, "slate")


def initials(name):
    """'Cindy Mayer' -> 'CM'."""
    return "".join(part[0] for part in (name or "").split()[:2]).upper()


def star_icons(value):
    """4.3 -> ['star', 'star', 'star', 'star', 'star_half']; empty stars are 'empty'."""
    value = float(value or 0)
    icons = []
    for i in range(1, 6):
        if value >= i - 0.25:
            icons.append("star")
        elif value >= i - 0.75:
            icons.append("star_half")
        else:
            icons.append("empty")
    return icons


def icon_font_url():
    names = ",".join(sorted(ICON_NAMES))
    return ("https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:"
            "opsz,wght,FILL,GRAD@20..24,400,0..1,0"
            f"&icon_names={quote(names, safe=',')}&display=block")


def init_app(app):
    app.add_template_filter(lira)
    app.add_template_filter(day_month)
    app.add_template_filter(full_date)
    app.add_template_filter(tone)
    app.add_template_filter(initials)
    app.add_template_filter(star_icons)
    app.add_template_global(date_range)
    app.add_template_global(safe_url)
    app.add_template_global(date.today, name="today")

    @app.context_processor
    def inject_ui():
        user = current_user()
        role = user.get("role") if user else None
        return {
            "current_user": user,
            "nav_links": build_links(NAV_LINKS.get(role, NAV_LINKS[None]),
                                     active="admin" if request.blueprint == "admin" else None),
            "admin_tabs": build_links(ADMIN_TABS),
            "icon_font_url": icon_font_url(),
        }
