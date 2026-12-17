"""Student: payment step for an enrollment (#29, FR-10).

These routes are added to the student blueprint (app/routes/student.py) in their own module,
like app/routes/wishlist.py. They reuse the enrollment SQL and checks of student.py without
changing them, and add a checkout page, a receipt and the student's payment history.

How the payment is stored (Milestone 2, Sections 3 and 6): payment is made in advance, so
there is no separate Payment table. The amount paid and the payment method are columns of
EnrollsIn, written by the same INSERT that creates the enrollment, inside one transaction
that locks the session row and checks the capacity (the "Enroll in a session with payment"
operation of Section 8).

Card details are only checked for a plausible format (holder name, Luhn check on the card
number, expiry date not in the past, 3-4 digit CVC). They are never stored, logged or sent
back to the browser. This is a demo payment step: no real payment provider is called.
"""
import re
from datetime import date

from flask import abort, flash, g, redirect, render_template, request, url_for

from app.db import query, transaction
from app.routes.student import (
    ENROLLMENT_SESSION_SQL, INSERT_ENROLLMENT_SQL, LOCK_SESSION_SQL, PAYMENT_METHODS, bp,
    csrf_token, require_available, require_csrf, session_key,
)

CARD_METHODS = {"CREDIT_CARD", "DEBIT_CARD"}

# Shown on the checkout page and the receipt for bank transfers (demo account).
BANK_ACCOUNT = {
    "bank": "Kindling Demo Bank",
    "holder": "Kindling Hobby Workshops",
    "iban": "TR00 0000 0000 0000 0000 0000 00",
}

METHOD_CHOICES = [
    {"value": "CREDIT_CARD", "title": "Credit card", "icon": "credit_card",
     "lines": ["Pay now with a credit card."]},
    {"value": "DEBIT_CARD", "title": "Debit card", "icon": "credit_card",
     "lines": ["Pay now from your bank account with a debit card."]},
    {"value": "BANK_TRANSFER", "title": "Bank transfer", "icon": "account_balance",
     "lines": ["Send the amount to our account with your payment reference."]},
]

# What the student is paying for: the session with its workshop, category and instructor.
CHECKOUT_SUMMARY_SQL = """
    SELECT s.session_id, s.start_date, s.end_date, s.schedule, s.venue,
           w.workshop_id, w.title, w.price,
           c.name AS category, i.full_name AS instructor
    FROM WorkshopSession s
    JOIN Workshop w   ON w.workshop_id = s.workshop_id
    JOIN Category c   ON c.category_id = w.category_id
    JOIN Instructor i ON i.instructor_id = w.instructor_id
    WHERE s.session_id = %s
"""

# Receipt: the student's own enrollment in one session, with the recorded payment.
RECEIPT_SQL = """
    SELECT e.session_id, e.enrolled_at, e.amount_paid, e.payment_method, e.status, e.dropped_at,
           s.start_date, s.end_date, s.schedule, s.venue,
           w.workshop_id, w.title, c.name AS category, i.full_name AS instructor,
           st.full_name AS student, st.email
    FROM EnrollsIn e
    JOIN Student st        ON st.student_id = e.student_id
    JOIN WorkshopSession s ON s.session_id = e.session_id
    JOIN Workshop w        ON w.workshop_id = s.workshop_id
    JOIN Category c        ON c.category_id = w.category_id
    JOIN Instructor i      ON i.instructor_id = w.instructor_id
    WHERE e.student_id = %s AND e.session_id = %s
"""

# Payment history: every payment of the student, newest first.
PAYMENTS_SQL = """
    SELECT e.session_id, e.enrolled_at, e.amount_paid, e.payment_method, e.status,
           w.title, s.start_date, s.end_date
    FROM EnrollsIn e
    JOIN WorkshopSession s ON s.session_id = e.session_id
    JOIN Workshop w        ON w.workshop_id = s.workshop_id
    WHERE e.student_id = %s
    ORDER BY e.enrolled_at DESC, e.session_id DESC
"""

# Totals per payment method. WITH ROLLUP adds a last row with payment_method NULL that holds
# the grand total. Dropped enrollments are included: dropping out is not refunded.
PAYMENT_TOTALS_SQL = """
    SELECT payment_method, COUNT(*) AS payments, SUM(amount_paid) AS total
    FROM EnrollsIn
    WHERE student_id = %s
    GROUP BY payment_method WITH ROLLUP
"""


def payment_reference(session_id, student_id):
    """Reference that a bank transfer must quote, e.g. KD-000042-000107."""
    return f"KD-{session_id:06d}-{student_id:06d}"


def luhn_ok(number):
    """Luhn checksum of a card number given as a string of digits."""
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def parse_expiry(value):
    """'MM/YY' or 'MM/YYYY' -> (year, month), or None if the format is wrong."""
    m = re.fullmatch(r"(0[1-9]|1[0-2])\s*/\s*(\d{2}|\d{4})", value)
    if not m:
        return None
    month, year = int(m.group(1)), int(m.group(2))
    if year < 100:
        year += 2000
    return year, month


def validate_payment(form, today=None):
    """Return (values, errors) for the checkout form (NFR-04).

    values never contains the card number or the CVC, so they are not sent back to the page.
    """
    today = today or date.today()
    method = form.get("payment_method", "")
    holder = " ".join(form.get("card_holder", "").split())
    expiry = form.get("card_expiry", "").strip()
    values = {"payment_method": method, "card_holder": holder, "card_expiry": expiry}
    errors = {}

    if method not in PAYMENT_METHODS:
        errors["payment_method"] = "Choose a payment method."
    elif method in CARD_METHODS:
        if not holder:
            errors["card_holder"] = "Enter the name on the card."
        elif len(holder) < 2 or len(holder) > 100 or not all(ch.isalpha() or ch in " .'-" for ch in holder):
            errors["card_holder"] = "Use only letters, spaces and . ' - (2 to 100 characters)."

        number = re.sub(r"[\s-]", "", form.get("card_number", ""))
        if not number:
            errors["card_number"] = "Enter the card number."
        elif not number.isdigit() or not 13 <= len(number) <= 19:
            errors["card_number"] = "A card number has 13 to 19 digits."
        elif not luhn_ok(number):
            errors["card_number"] = "This card number is not valid. Check it for typing mistakes."

        parsed = parse_expiry(expiry)
        if not expiry:
            errors["card_expiry"] = "Enter the expiry date."
        elif parsed is None:
            errors["card_expiry"] = "Use the format MM/YY, for example 08/28."
        elif parsed < (today.year, today.month):
            errors["card_expiry"] = "This card has expired."

        cvc = form.get("card_cvc", "").strip()
        if not re.fullmatch(r"\d{3,4}", cvc):
            errors["card_cvc"] = "The security code is the 3 or 4 digits on the card."
    else:  # BANK_TRANSFER
        if form.get("transfer_confirmed") != "yes":
            errors["transfer_confirmed"] = "Confirm that you have sent the transfer with your payment reference."
    return values, errors


def _render_checkout(session_id, values, errors, status=200):
    student_id = g.user["id"]
    offer = query(ENROLLMENT_SESSION_SQL, (student_id, session_id), one=True)
    require_available(offer)
    summary = query(CHECKOUT_SUMMARY_SQL, (session_id,), one=True)
    if summary is None:
        abort(404)
    return render_template(
        "student/checkout.html",
        summary=summary,
        seats_left=offer["capacity"] - offer["active_count"],
        method_choices=METHOD_CHOICES,
        card_methods=CARD_METHODS,
        bank=BANK_ACCOUNT,
        reference=payment_reference(session_id, student_id),
        values=values,
        errors=errors,
        csrf_token=csrf_token(),
    ), status


@bp.get("/checkout/<session_id>")
def checkout(session_id):
    session_id = session_key(session_id)
    return _render_checkout(session_id, {"payment_method": "CREDIT_CARD", "card_holder": "", "card_expiry": ""}, {})


@bp.post("/checkout/<session_id>")
def pay(session_id):
    session_id = session_key(session_id)
    require_csrf()
    values, errors = validate_payment(request.form)
    if errors:
        return _render_checkout(session_id, values, errors, 400)

    student_id = g.user["id"]
    # The same transaction as student.enroll: lock the session, re-check that it is open,
    # not full and not enrolled already, then insert the enrollment with its payment.
    with transaction() as cur:
        cur.execute(LOCK_SESSION_SQL, (session_id,))
        if cur.fetchone() is None:
            abort(404)
        cur.execute(ENROLLMENT_SESSION_SQL + " FOR UPDATE OF w", (student_id, session_id))
        offer = cur.fetchone()
        require_available(offer)
        cur.execute(INSERT_ENROLLMENT_SQL, (student_id, session_id, offer["price"], values["payment_method"]))
    flash("Payment received. You are enrolled.", "success")
    return redirect(url_for("student.receipt", session_id=session_id), code=303)


@bp.get("/enrollments/<session_id>/receipt")
def receipt(session_id):
    session_id = session_key(session_id)
    row = query(RECEIPT_SQL, (g.user["id"], session_id), one=True)
    if row is None:
        abort(404)
    return render_template(
        "student/receipt.html",
        r=row,
        method_label=PAYMENT_METHODS.get(row["payment_method"], row["payment_method"]),
        reference=payment_reference(session_id, g.user["id"]),
        bank=BANK_ACCOUNT,
    )


@bp.get("/payments")
def payments():
    student_id = g.user["id"]
    totals = query(PAYMENT_TOTALS_SQL, (student_id,))
    by_method = [t for t in totals if t["payment_method"] is not None]
    grand = next((t for t in totals if t["payment_method"] is None), None)
    return render_template(
        "student/payments.html",
        rows=query(PAYMENTS_SQL, (student_id,)),
        by_method=by_method,
        grand=grand,
        payment_methods=PAYMENT_METHODS,
    )
