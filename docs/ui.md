# Kindling UI guide

How to build pages in this repo. You can see every component live at **`/ui`** when the app is
running. Its source, `app/templates/ui/styleguide.html`, is the best place to copy calls from.

- [1. How the pieces fit](#1-how-the-pieces-fit)
- [2. Page recipe](#2-page-recipe)
- [3. Page map: endpoints, templates, issues](#3-page-map-endpoints-templates-issues)
- [4. Macros: `macros/ui.html`](#4-macros-macrosuihtml)
- [5. Form macros: `macros/forms.html`](#5-form-macros-macrosformshtml)
- [6. Filters and globals (`app/ui.py`)](#6-filters-and-globals-appuipy)
- [7. CSS classes](#7-css-classes)
- [8. Brand](#8-brand)
- [9. Checklist before you open a PR](#9-checklist-before-you-open-a-pr)

## 1. How the pieces fit

```
app/ui.py                    nav links per role, admin tabs, safe_url, filters, icon list
app/templates/
  base.html                  <head>, skip link, header, flashes, <main>, footer
  partials/header.html       logo · search · role links · account (reads current_user)
  partials/footer.html
  partials/flashes.html      flash(msg, "success" | "error" | "info") → alert
  macros/ui.html             display components (cards, ratings, badges, tabs, reviews…)
  macros/forms.html          form fields with error display
  ui/styleguide.html         /ui: every component with sample data
app/static/css/
  tokens.css                 design tokens (generated from the design system; don't edit)
  kindling.css               every kd-* class: components, page patterns, utilities
app/static/img/kindling-mark.svg (symbol, also the favicon), kindling-mark-inverse.svg, favicon-32.png
docs/brand/                  logo package: lockups (SVG + PNG) for the report and slides
```

The rest of this section covers the user, header links, icons and fonts.

**Who is signed in.** Templates get `current_user`, which is `g.user`, or `None` for a guest.
Login (#19) owns how the user is remembered. All it has to do is set this in a
`before_request` handler:

```python
g.user = {"id": 12, "role": "student", "full_name": "Cindy Mayer"}  # role: student | instructor | admin
```

**Header links.**

- The header shows the `NAV_LINKS` for the user's role. Admin pages show `ADMIN_TABS`.
- Both lists are in `app/ui.py`.
- A link appears only once its endpoint is registered, so your page shows up in the menu as soon
  as you add the route.
- If you need a different endpoint name, change it in `app/ui.py`, which is the only place it
  is set.

**Icons.**

- The icons are Material Symbols Rounded.
- The font is loaded as a subset, so **only the names in `ICON_NAMES` (`app/ui.py`) render**.
  Add a name there when you use a new icon.
- Use the `icon()` macro, or `<span class="kd-icon" aria-hidden="true">name</span>`.

**Fonts.** Plus Jakarta Sans 400–800 from Google Fonts, linked in `base.html`.

## 2. Page recipe

```jinja
{% extends "base.html" %}
{% from "macros/ui.html" import page_title, workshop_card, empty_state %}

{% block title %}My wishlist{% endblock %}
{% block description %}Workshops you saved for later.{% endblock %}

{% block content %}
  {{ page_title("My wishlist", "Workshops you saved for later") }}
  {% if rows %}
    <div class="kd-grid">
      {% for w in rows %}
        {{ workshop_card(w, url_for('main.workshop_detail', workshop_id=w.workshop_id),
                         remove_url=url_for('student.wishlist_remove', workshop_id=w.workshop_id)) }}
      {% endfor %}
    </div>
  {% else %}
    {{ empty_state("favorite", "Nothing saved yet", "Tap the heart on a workshop to keep it here.",
                   url_for('main.catalog'), "Browse workshops") }}
  {% endif %}
{% endblock %}
```

### `base.html` blocks

| Block | Use |
|---|---|
| `title` | The page name. The tab shows `"<title> · Kindling"`. |
| `description` | One sentence for `<meta name="description">`, which helps Lighthouse. |
| `band` | A full-width area between the header and `<main>`, such as the home hero or the dark band of the workshop detail page. Wrap its content in `<div class="kd-container">`. |
| `content` | The page itself. It is already inside `kd-container kd-section`, so don't add another container. |
| `head` | Extra `<head>` tags. This is rarely needed. Don't use it for `<style>`. |
| `main_class` | Extra classes on `<main>`. This is rarely needed. |

`kd-section` is a vertical stack with 32 px gaps. Each direct child of `content` is one section.

### Page patterns

| Page type | Structure |
|---|---|
| List or grid page | `page_title(...)`, then `<div class="kd-grid">` of `workshop_card`, or `empty_state`. |
| Category grid | `<div class="kd-grid kd-grid--compact">`, which keeps two columns on phones. |
| Search results | `page_title`, then the `kd-chips` filter row, then `<div class="kd-results">` of `result_row`. |
| Form page | `<div class="kd-narrow">` (or `kd-panel`) holding a `<form class="kd-stack">` built from `forms.html`, ending with `<div class="kd-actions">`. |
| Two fields side by side | `<div class="kd-form-grid">`. A field that should span both columns gets `class="kd-span"`. |
| Admin page | `page_title("Admin")`, `tabs(admin_tabs, "Admin sections")`, then `<div class="kd-table-wrap"><table class="kd-table">`. |
| Workshop detail | See the skeleton below. |

The workshop detail page has a dark band, with a buy box on the right that overlaps the band:

```jinja
{% block band %}
<section class="kd-band">
  <div class="kd-container kd-split kd-section">
    <div class="kd-stack">
      <nav class="kd-breadcrumb" aria-label="Breadcrumb">…</nav>
      <h1 class="heading-1">{{ w.title }}</h1>
      {{ rating(w.avg_rating, w.review_count, large=true) }}
    </div>
    <aside class="kd-buybox" aria-label="Enroll">
      {{ tile(w.category) }}
      <div class="kd-buybox__body">… price, choice_cards of sessions, buttons …</div>
    </aside>
  </div>
</section>
{% endblock %}
{% block content %}
<div class="kd-split"><div class="kd-section kd-section--lg"> … about, sessions, reviews … </div></div>
{% endblock %}
```

The design canvas has screens for every page. Ask the UI owner (mkarakuzu) for access. Build
pages to match it, using the macros and classes below.

## 3. Page map: endpoints, templates, issues

Use these endpoint names, so that the header, tabs and links connect up without extra code.
The **(suggested)** rows are names nobody has used yet. Keep them unless you have a reason not to.

| Page | Endpoint | Template | Issue |
|---|---|---|---|
| Home | `main.index` | `index.html` | done |
| Catalog with category filter | `main.catalog` (`?category_id=`) | `catalog.html` | #26 |
| Workshop detail | `main.workshop_detail(workshop_id)` | `workshop_detail.html` | #27 |
| Keyword search | `main.search` (`?q=`) | `search.html` | #31 |
| Log in | `auth.login` | `auth/login.html` | #19 |
| Sign up (student and instructor) | `auth.register` | `auth/register.html` | #18, #70 |
| Log out | `auth.logout` (**POST**) | none | #20 |
| My enrollments and drop out | `student.enrollments` | `student/enrollments.html` | #28 |
| Enroll and pay | `student.enroll(session_id)` (suggested) | `student/enroll.html` | #28, #29 |
| Wishlist | `student.wishlist`, `student.wishlist_add/remove(workshop_id)` (suggested, POST) | `student/wishlist.html` | #25 |
| Write, edit or delete a review | `reviews.form(workshop_id)` (GET/POST), `reviews.delete(workshop_id)` (POST) | `reviews/form.html` | #30 |
| My workshops | `instructor.workshops` | `instructor/workshops.html` | #24 |
| Sessions of a workshop | `instructor.sessions(workshop_id)` (suggested) | `instructor/sessions.html` | #22 |
| Admin approvals | `admin.approvals` | `admin/approvals.html` | #23 |
| Admin categories | `admin.categories` | `admin/categories.html` | #21 |
| Admin user bans | `admin.user_bans` (GET), `admin.ban_user` (POST), `admin.lift_user_ban(user_ban_id)` (POST) | `admin/user_bans.html` | #32 |
| Admin workshop bans | `admin.workshop_bans` | `admin/workshop_bans.html` | #33 |
| Moderation log | `admin.moderation_log` | `admin/moderation_log.html` | #34 |
| UI style guide | `styleguide.index` (`/ui`) | `ui/styleguide.html` | n/a |

Rules for routes:

- Each admin page can live in its own module that adds routes to the shared admin blueprint.
  This keeps people's work in separate files. See `app/routes/admin_user_bans.py`:
  `from app.routes.admin import bp`, then import the module in `create_app()` before
  `register_blueprint(admin_bp)`.
- Every action that changes data is a `<form method="post">`. Never use a GET link for these.
- After a successful POST, call `flash()` and then `redirect()`.

## 4. Macros: `macros/ui.html`

Import them with `{% from "macros/ui.html" import workshop_card, rating %}`.

| Macro | Data it expects | Notes |
|---|---|---|
| `icon(name, fill=false)` | An icon name from `ICON_NAMES`. | Decorative (`aria-hidden`). |
| `tile(category, size="")` | A category name. | A coloured 16:9 tile that stands in for a photo. `size="mini"` makes a 64×36 thumbnail. The colour comes from `CATEGORY_TONES`. |
| `stars(value)` | A number from 0 to 5. | Decorative. Pair it with a number. |
| `rating(avg, count, large=false, count_label=none)` | An average and a count. | Shows "4.3 ★★★★½ (10)". A count of 0 gives "No reviews yet". Includes an `aria-label`. |
| `badge(text, tone=none, icon_name=none)` | — | `tone` is one of `success`, `danger`, `brand` or `highlight`. Leave it empty for neutral. |
| `seat_state(seats)` | An int, or None. | Shows "6 seats left", "Only 2 seats left" or "Full". |
| `workshop_card(w, url, remove_url=none)` | A **Q-01 row** (see below). | Goes in `kd-grid`. `remove_url` shows the wishlist heart, which sends a POST. The title is an `<h2>`, so put the grid right under the page `<h1>` or an `<h2>` section, never under an `<h3>`. |
| `result_row(w, url)` | A Q-01 or Q-02 row. | Goes in `kd-results`. A list layout for search. |
| `alert(message, tone="info")` | — | `tone` is `info`, `success` or `danger`. Flashes use it automatically. |
| `empty_state(icon_name, title, text, action_url=none, action_label=none)` | — | Use it for every list that can be empty. |
| `tabs(links, label)` | `[{label, href, current}]` | Pass `admin_tabs` on admin pages. |
| `page_title(title, subtitle=none)` | — | Renders the page `<h1>`. Use `{% call page_title(...) %}<a class="kd-btn …">…</a>{% endcall %}` to put an action button on the right. |
| `review(r, own=false, edit_url=none, delete_url=none)` | `{full_name, rating, reviewed_at, comment}` | `own=true` highlights the review and shows Edit and Delete. Delete sends a POST. |
| `category_card(c, url=none)` | `{name, workshop_count}` | Home page category grid. |

**The workshop row shape.** `workshop_card` and `result_row` read these keys. Select them in
your SQL with exactly these aliases. You need `workshop_id` to build `url`:

```
workshop_id, title, category, instructor, price, avg_rating, review_count,
next_run_start (date | None), free_seats_next_run (int | None),
schedule (optional, e.g. "Thursdays 19:00–21:00")
```

## 5. Form macros: `macros/forms.html`

Import them with `{% from "macros/forms.html" import field, select, textarea, segmented, choice_cards %}`.

| Macro | Notes |
|---|---|
| `field(name, label, value="", type="text", errors=none, hint=none, required=false, attrs={})` | Use `attrs` for extra attributes, e.g. `{"min": 0, "step": "0.01", "autocomplete": "email"}`. |
| `select(name, label, options, selected=none, errors=none, hint=none, placeholder=none, required=false)` | `options` is a list of `(value, label)` pairs. |
| `textarea(name, label, value="", errors=none, hint=none, required=false, placeholder="", maxlength=none)` | — |
| `segmented(name, legend, options, selected=none)` | 2–4 short radio options as `(value, label)` pairs, e.g. a role picker. |
| `choice_cards(name, legend, options, selected=none, errors=none)` | Large radio cards. Each option is `{value, title, icon?, lines?}`. Use them for payment methods or for picking a session. |

**Validation (NFR-04).**

1. The route builds `errors = {"price": "Enter a price of 0 or more."}`.
2. If `errors` is not empty, it re-renders the same template with the submitted values and
   `errors`, and returns status 400.
3. Each field shows its message in red and sets `aria-invalid` and `aria-describedby`.
4. Put `{{ alert("Please fix the fields marked below.", "danger") }}` above the form.

```python
errors = {}
if not title.strip():
    errors["title"] = "Enter a title."
if errors:
    return render_template("instructor/workshop_form.html", form=request.form, errors=errors), 400
```

```jinja
{{ field("title", "Title", form.title, errors=errors, required=true) }}
```

## 6. Filters and globals (`app/ui.py`)

| Name | Example |
|---|---|
| `x\|lira` | `1250` → `₺1,250` |
| `d\|day_month` | → `30 Dec` |
| `d\|full_date` | → `30 Dec 2026` |
| `date_range(a, b)` | → `30 Dec – 25 Feb 2027` |
| `name\|tone` | `"Pottery"` → `violet` (used as `kd-tone-violet`) |
| `name\|initials` | `"Cindy Mayer"` → `CM` |
| `safe_url(endpoint, **values)` | Like `url_for`, but returns `None` if the endpoint doesn't exist yet. Use it in shared UI. In your own page, use `url_for`. |
| `current_user`, `nav_links`, `admin_tabs` | Injected into every template. |

## 7. CSS classes

Everything is in `app/static/css/kindling.css`, which is split into commented sections. Use only
these classes. **Never write inline `style=""`, `<style>` blocks or hex colours.** If something
is missing, add a class to `kindling.css` in the matching section, use tokens
(`var(--brand)`, `var(--space-4)`, …), and add an example to `/ui`.

| Group | Classes |
|---|---|
| Layout | `kd-container`, `kd-section` (`--lg`), `kd-stack`, `kd-row`, `kd-between`, `kd-split` (main + 360 px aside), `kd-grid` (`--3`, `--compact`), `kd-narrow`, `kd-panel` (`--raised`, `--lg`), `kd-divider` |
| Type | `display`, `heading-1`, `heading-2`, `heading-3`, `body-lg`, `body-sm`, `kd-muted`, `kd-eyebrow`, `kd-meta-line`, `kd-price` (`--lg`), `kd-measure` |
| Buttons | `kd-btn` with `--primary`, `--secondary`, `--ghost`, `--danger`, `--danger-outline`; sizes `--sm`, `--lg`, `--icon`, `--block` |
| Forms | `kd-field`, `kd-label`, `kd-input`, `kd-textarea`, `kd-hint`, `kd-error`, `kd-field--error`, `kd-form-grid`, `kd-span`, `kd-seg`, `kd-choice`, `kd-fieldset`, `kd-actions` (`--stack`) |
| Status | `kd-badge` (`--success`, `--danger`, `--brand`, `--highlight`), `kd-seats` (`--none`), `kd-alert` (`--success`, `--danger`, `--brand`), `kd-rating` (`--lg`), `kd-stars`, `kd-big-rating` |
| Content | `kd-card`, `kd-tile`, `kd-tone-*`, `kd-mini-tile`, `kd-result(s)`, `kd-review(s)`, `kd-empty`, `kd-chips` / `kd-chip`, `kd-tabs` / `kd-tab`, `kd-table-wrap` + `kd-table` (`kd-num` for numeric cells), `kd-avatar`, `kd-breadcrumb`, `kd-facts` (a `<dl>` of key facts, each pair in a `<div>`) |
| Page parts | `kd-hero`, `kd-mosaic`, `kd-stats`, `kd-band`, `kd-buybox`, `kd-dialog` |
| Utilities | `kd-gap-0`, `kd-gap-1`, `kd-gap-2`, `kd-gap-3`, `kd-gap-6` (override a stack's or row's gap), `kd-self-start`, `kd-visually-hidden` |

**Breakpoints:**

- `kd-grid`: 1 column, 2 columns from 560 px, 4 columns from 1024 px.
- `kd-grid--compact`: 2 columns, then 3 from 768 px, then 4 from 1024 px.
- Header: links move into a menu below 900 px.
- `kd-split`: stacks below 1024 px. Its columns can shrink below their content, so a wide table inside stays in its own scroll box.
- `kd-form-grid`: 2 columns from 768 px.

Every page must work from 320 px to 1920 px (NFR-03):

- The page itself never scrolls sideways. Only `kd-table-wrap`, `kd-chips` and `kd-tabs` scroll
  sideways, inside their own box.
- Wrap every table in `<div class="kd-table-wrap">`. On phones it scrolls instead of squeezing
  the page. If the table is long, give the wrapper `role="region"`, an `aria-label` and
  `tabindex="0"` so keyboard users can scroll it.
- Use `kd-visually-hidden` for labels that only screen readers need. `kd-table-wrap` keeps them
  inside the table.

## 8. Brand

- **Name:** Kindling.
- **Logo:** a violet rounded square with a white flame and an amber spark above two crossed
  sticks.
  - The web app's files are in `app/static/img/`.
  - The full package (lockups, one-colour versions, PNGs) is in `docs/brand/`. See its README.
- **Colour:**
  - Brand violet `--brand` (#6532d6) is the main colour.
  - Ink `--ink` is for text.
  - Ratings use amber `--rating`.
  - Each category has a tile colour (`CATEGORY_TONES` in `app/ui.py`). New categories fall back
    to slate.
- **Type:** Plus Jakarta Sans. Headings use weight 800 with tight letter-spacing.
- **Tone of copy:** short, plain and friendly. Use sentence case for buttons ("Enroll and pay",
  "Add to wishlist").

Tokens come from the Kindling design system (`tokens.css`, generated). Brand changes go through
the UI owner, so don't edit tokens in a feature PR.

## 9. Checklist before you open a PR

- [ ] The template extends `base.html`, sets `title`, and has exactly one `<h1>`. `page_title`
  renders the `<h1>`, so there is still only one.
- [ ] No inline styles, `<style>` blocks or hex colours. Existing macros are used where they fit.
- [ ] Every form field has a label, and errors re-render with the submitted values.
- [ ] Actions that change data use POST, followed by `flash()` and `redirect()`.
- [ ] Any new icon names are added to `ICON_NAMES`.
- [ ] Checked at 320, 768, 1280 and 1920 px, with no sideways scrolling of the page.
- [ ] Lighthouse accessibility score is at least 90 (NFR-08). To run it from the command line:
  `npx lighthouse http://127.0.0.1:5000/<page> --only-categories=accessibility --view`. For a
  signed-in page, add `--extra-headers='{"Cookie": "access_token=<your cookie>"}'`, copying
  the cookie from the browser's dev tools.
- [ ] Headings go down one level at a time: `<h1>`, then `<h2>`, then `<h3>`.
