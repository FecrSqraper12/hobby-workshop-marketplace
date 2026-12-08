# AGENTS.md

Instructions for AI coding agents (Claude Code, Codex, Cursor, Copilot, ...) and for people
working in this repository. Read this file before you change anything.

## Project

**Kindling: Hobby Workshop Marketplace.** This is a course project for BBF 302E Database Systems.
Instructors publish small hobby workshops and their scheduled runs (sessions). Students browse,
search, wishlist, enroll, pay and review. Admins approve instructors and workshops, manage
categories and ban users or workshops.

- Stack: Python 3 + Flask (app factory and blueprints), Jinja templates, MySQL 8 via
  `mysql-connector-python`.
- The database is the graded part, so the SQL must stay visible and hand-written.

## Hard rules

1. **No ORM and no SQLite.** Don't use SQLAlchemy, Peewee or similar. Write raw SQL against MySQL.
2. **Run all SQL through `app/db.py`.**
   - Reads: `query(sql, params, one=False)` returns dicts.
   - Writes: `execute(sql, params)` commits and returns `lastrowid`.
   - Always use `%s` placeholders. Never build SQL with f-strings or `+` on user input.
3. **Never push to `main`.**
   - Create a branch (`feature/...`, `fix/...`, `ui/...`) and open a pull request.
   - Each team member commits their own work from their own GitHub account.
4. **Commit or push only when your human asks.** Don't commit `.env` or other secrets.
5. **Follow the UI system.** For pages, see [UI rules](#ui-rules) below and the full guide in
   [docs/ui.md](docs/ui.md).
6. **Write all user-facing text in English.**

## Setup

```bash
cp .env.example .env              # if port 3306 is taken locally, set MYSQL_PORT=3307
docker compose up -d              # MySQL 8 in container hwm-mysql
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m scripts.init_db --seed  # drop + create all tables from schema/, then seed
flask --app run run --debug       # http://127.0.0.1:5000
```

To check that things work:

- `GET /health` returns the table row counts.
- `GET /ui` is the living UI style guide.
- `python -m scripts.init_db --seed --scale 10` loads 10x data, which NFR-05 needs.

## Map of the repo

| Path | What lives there |
|---|---|
| `schema/<Table>.sql` | One `CREATE TABLE` per table. `scripts/init_db.py` `TABLE_ORDER` sets the FK order. |
| `seed/<table>.py` | Faker seed data per table (see `seed/README.md`). |
| `sql/crud/*.sql` | Reference INSERT, UPDATE and DELETE statements per table. |
| `sql/queries/q0N_*.sql` | The named complex queries Q-01 to Q-06. Routes copy these into Python strings. |
| `scripts/init_db.py` | Rebuilds the database from scratch (NFR-06). |
| `app/__init__.py` | `create_app()`: config, db, `ui.init_app`, and the blueprint registrations. |
| `app/db.py` | Connection per request, `query()` and `execute()`. |
| `app/ui.py` | UI glue: nav links per role, admin tabs, `safe_url`, Jinja filters, icon list. |
| `app/routes/*.py` | One blueprint per area: `main`, `auth`, `student`, `instructor`, `admin`, `styleguide`. |
| `app/templates/base.html` | The layout every page extends. |
| `app/templates/partials/` | Header, footer and flash messages, which `base.html` includes. |
| `app/templates/macros/ui.html` | Display components: cards, ratings, badges, alerts, tabs, reviews, and so on. |
| `app/templates/macros/forms.html` | Form fields with built-in error display. |
| `app/templates/ui/styleguide.html` | Every component with example calls, served at `/ui`. |
| `app/static/css/tokens.css` | Design tokens (colours, type, spacing). Generated, so don't hand-edit. |
| `app/static/css/kindling.css` | All component and page classes (`kd-*`). |
| `app/static/img/` | Logo marks. |
| `docs/ui.md` | The UI guide: page recipe, macros, classes and endpoint names. |

## Adding a feature (the usual path)

1. Put the SQL in `sql/crud/` or `sql/queries/` if it is new. Keep the comment header style
   used in those files.
2. Add the route to the right blueprint in `app/routes/`. If the blueprint is new, register it
   in `app/__init__.py`.
   - Use the endpoint names from `app/ui.py` and the page map in `docs/ui.md`. The header and
     admin tabs link to them automatically once they exist.
3. Write the template:
   - `{% extends "base.html" %}`
   - Import macros from `macros/ui.html` and `macros/forms.html`.
   - Don't add a `<style>` block and don't use inline `style=""`.
4. Validate input on the server.
   - Collect the problems in an `errors` dict (field name to message) and re-render the form
     with the submitted values (NFR-04).
   - On success, call `flash("...", "success")` and redirect.
5. Run the app and check the page at 320 px, 768 px and 1280 px width.

## UI rules

The full guide is [docs/ui.md](docs/ui.md). The short version:

- **Extend `base.html`.** Put the page in `{% block content %}` and a full-width hero or dark
  band in `{% block band %}`.
- **Use the macros** for anything that already exists. These include workshop cards, search
  result rows, ratings, seat states, badges, alerts, empty states, tabs, reviews and form
  fields. Check `/ui` first.
- **Use only `kd-*` classes and CSS variables.**
  - Never write hex colours or inline styles.
  - If you really need a new class, add it to `app/static/css/kindling.css` in the matching
    section and show it on `/ui`.
- **Leave the brand alone.** Don't change fonts, colours or the logo. That is the UI owner's
  call (see [project roles](#project-roles)).
- **Links in shared UI:** use `safe_url('endpoint')`. It returns `None` while a teammate's route
  doesn't exist yet, so hide the link when it is `None`.
- **Signed-in user:** templates read `current_user`, which is `g.user`. Login (#19) must set
  `g.user = {"id": ..., "role": "student"|"instructor"|"admin", "full_name": ...}` in a
  `before_request` handler. Guests have `g.user` unset.
- **Icons:** Material Symbols Rounded, loaded as a subset. If you use a new icon name, add it
  to `ICON_NAMES` in `app/ui.py`, or it will render as plain text.
- **Accessibility (NFR-08, Lighthouse ≥ 90):**
  - One `<h1>` per page.
  - Every input has a label (the form macros handle this).
  - Images have `alt`.
  - Icon-only buttons have `aria-label`.
  - Mark the current link or tab with `aria-current="page"`.
- **Responsive (NFR-03):** layouts must work from 320 px to 1920 px. Use `kd-grid`, `kd-split`,
  `kd-form-grid` and `kd-stack` rather than fixed widths.

## SQL conventions

- Table names are PascalCase (`Workshop`, `WorkshopSession`, `EnrollsIn`).
- Column names are snake_case.
- A workshop is visible in the catalog when it has `approval_status = 'APPROVED'` and
  `is_published = TRUE`, and has no active `WorkshopBan`. An active ban is one with
  `lifted_at IS NULL`. Use the same rules everywhere students see workshops: Q-01, Q-02 and
  `CATEGORY_COUNTS_SQL` in `app/routes/main.py`.
- Open question: Q-01 and Q-02 still show the workshops of an instructor who has an active
  `UserBan`. Decide this as a team, then change all three queries together.
- Keep the queries readable. The TA reads them.

## Project roles

Issue owners are on GitHub. Ask before you rewrite someone else's files.

The UI system belongs to **mkarakuzu**: `app/ui.py`, `base.html`, `partials/`, `macros/`,
`static/css/` and `docs/ui.md`.
