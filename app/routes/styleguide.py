"""Living style guide at /ui: every Kindling component rendered with sample data.

Open it before building a page, and copy the macro calls from
app/templates/ui/styleguide.html. The sample rows below have the same shape as the
query results the real pages pass to the macros (Q-01 for workshop cards).
"""
from datetime import date

from flask import Blueprint, render_template

bp = Blueprint("styleguide", __name__)

SAMPLE_WORKSHOPS = [
    {"workshop_id": 115, "title": "Advanced Wheel Throwing", "category": "Pottery", "instructor": "Michael Rice",
     "price": 610, "avg_rating": 3.6, "review_count": 19, "next_run_start": date(2026, 12, 30),
     "free_seats_next_run": 6, "schedule": "Thursdays 19:00–21:00"},
    {"workshop_id": 131, "title": "Beginner Swing Dance", "category": "Dance", "instructor": "Natalie Holt",
     "price": 981, "avg_rating": 4.2, "review_count": 13, "next_run_start": date(2026, 12, 26),
     "free_seats_next_run": 3, "schedule": "Thursdays 14:00–17:00"},
    {"workshop_id": 0, "title": "Intermediate Acoustic Guitar", "category": "Music", "instructor": "Mark Garcia",
     "price": 1779, "avg_rating": 3.6, "review_count": 10, "next_run_start": date(2026, 12, 23),
     "free_seats_next_run": 0},
    {"workshop_id": 198, "title": "Weekend Resin Jewelry", "category": "Jewelry Making", "instructor": "Rachel Cooper",
     "price": 1522, "avg_rating": None, "review_count": 0, "next_run_start": None, "free_seats_next_run": None},
]

SAMPLE_REVIEWS = [
    {"full_name": "Cindy Mayer", "rating": 3, "reviewed_at": date(2026, 12, 3),
     "comment": "Decent workshop, expected more practice time."},
    {"full_name": "Christopher Stevens", "rating": 5, "reviewed_at": date(2026, 11, 25),
     "comment": "Absolutely loved it, highly recommended."},
]

SAMPLE_BANS = [
    {"name": "Rebecca Lee", "type": "Student", "reason": "Scamming other users.",
     "banned_at": date(2026, 10, 30), "by": "Brian Carter", "active": True},
    {"name": "Ashley Norman", "type": "Instructor", "reason": "Scamming other users.",
     "banned_at": date(2026, 5, 6), "by": "Brian Carter", "active": True},
    {"name": "Dylan Gray", "type": "Student", "reason": "Abusive language in messages.",
     "banned_at": date(2026, 11, 5), "by": "Chloe Bennett", "active": False},
]

COLOR_TOKENS = [
    "surface", "surface-sunken", "surface-inverse", "line", "line-strong", "ink", "ink-muted",
    "brand", "brand-strong", "brand-soft", "success", "success-soft", "danger", "danger-soft",
    "rating", "highlight", "focus", "tile-violet", "tile-indigo", "tile-teal", "tile-amber",
    "tile-rose", "tile-slate",
]


@bp.get("/ui")
def index():
    return render_template(
        "ui/styleguide.html",
        workshops=SAMPLE_WORKSHOPS,
        reviews=SAMPLE_REVIEWS,
        bans=SAMPLE_BANS,
        colors=COLOR_TOKENS,
        errors={"price": "Enter a price of 0 or more."},
    )
