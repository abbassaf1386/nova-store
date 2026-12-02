# Changelog

All notable changes to NOVA. Format loosely follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Changed
- **PostgreSQL is now the only supported database.** SQLite support, the `DB_ENGINE` switch, the SQLite backup/migration
  scripts and the SQLite CI leg are gone. Concurrency tests always run (no more skipping).
- CI tests, `make test` and Docker all use PostgreSQL 16.

### Removed
- Bundled `db.sqlite3`, compiled `__pycache__` files and an uploaded sample avatar from the repository.
- Image-scraping commands (`fetch_real_product_images`, `download_product_images`) and the remote third-party photo URLs
  that historical migrations used to hot-link. Catalogue images are the bundled original illustrations.
- Dead Django admin module and screenshot helper script.

## [1.1.0] — 2026-11-28

Run `python manage.py migrate` (website `0030`, account `0008`). Back up the database first.
**Deployment change:** production is now HTTPS-by-default. A plain-HTTP trial must set `DJANGO_HTTPS=0` (the shipped
`.env.example` and `docker-compose.yml` do); a public site must set `DJANGO_HTTPS=1`, `DJANGO_BEHIND_HTTPS_PROXY=1`,
an `https://` `DJANGO_CSRF_TRUSTED_ORIGINS` and `NOVA_NGINX_CONF=nginx.https.conf` (see the README).

### Fixed
- **API idempotency:** reusing an `Idempotency-Key` with the same items but a different address, name, phone or city
  was accepted as a duplicate. The order now stores a fingerprint of the whole request; any difference is `409`.
- **Payment start** had no locking: two clicks could create two live payments. It now locks the order, refuses while a payment is
  being verified and reuses a live bank page.
- **Payment verification** called the bank inside a database transaction while holding row locks. It is now
  claim → bank call (no lock) → record; parallel callbacks are claimed exactly once.
- **Docs:** documentation now matches the code regarding online payments.
- Fake-gateway redirect URL-encodes its parameters.

### Added
- Payment states `verifying` and `needs_refund` (money confirmed for an order that could no longer be paid; shown to the owner
  with an alert and an orders filter). Orders cannot be cancelled while their payment is being verified.
- `website/uploads.py`: shared image validator (JPG/PNG/WebP, real content, ≤ 5 MB, ≤ 6000 px, random file names) for product photos and avatars.
- `deploy/nginx.https.conf` (TLS, HTTP→HTTPS), `deploy/nova-media.inc` (images-only media with `nosniff` + CSP sandbox).
- System checks `nova.W001/W002`, a friendly CSRF failure page.
- Tests: `test_idempotency`, `test_payment_races` (no network under a transaction), `test_postgres_concurrency`
  (parallel buyers/callbacks/pay-clicks; mandatory on the PostgreSQL CI leg), `test_security`.
- CI: PostgreSQL leg fails if the race tests were skipped; `check --deploy --fail-level WARNING`; `docker` job validates compose,
  both nginx configs, builds the image and waits for its health check. Coverage gate raised to 70 %.

### Security
- `SESSION_COOKIE_SECURE`/`CSRF_COOKIE_SECURE`/HSTS/redirect follow one switch (`DJANGO_HTTPS`); `SameSite=Lax`, HttpOnly CSRF cookie,
  `https://`-only trusted origins in HTTPS mode, upload size limits, non-executable upload permissions.

## [1.0.0] — 2026-11-28

Run `python manage.py migrate` (migration `0029` cleans up the schema and adds payments). Back up the database first.

### Added
- **Online payments** (Zarinpal REST v4, sandbox by default) with an offline demo gateway: `Payment` model, `services/payments.py`,
  pay button in *My orders*, result page, `POST /api/v1/orders/<id>/payment/` and tests.
- Product form in the owner dashboard now edits **sizes, colours and stock** and can create a new category on the fly,
  so the whole catalogue is managed in one place.

### Changed
- The owner dashboard is the single admin: the Django admin site, `catalog_admin` views and their URLs are gone.
- `category` → `Category`; routes renamed (`mag` → `product`, product management under `/website/ops/products/`).
- Orders survive deletion of a customer account (`SET_NULL`); prices are whole Toman (`decimal_places=0`).
- Cart snapshot loads variants in one query (was several queries per cart line); shipping fallback now uses the configured far-zone fee.
- API product images use the same `display_image_url` as the storefront.
- Tests live in `tests/` packages; `product.js` and about 90 templates lines were un-minified; the Dockerfile is multi-stage.

### Removed
- Unused code and data: legacy single-product columns on `Order`, direct `Product.stock`/`track_stock`, `Tag`, `Product_image`,
  `BrandModel` and its page, `BuyingQuestion` (replaced by support tickets), the wishlist JSON endpoint, five extra seed commands,
  unused templates and ~25 % of the stylesheet (admin theme, dead selectors, unused CSS variables), unused font formats.

### Fixed
- `/sitemap.xml` imported its models from the wrong module and failed with `ImportError`.

## [0.9.0 and earlier]

Run `python manage.py migrate` after updating: migrations `0026`–`0028` restructure support tickets (data is
converted automatically; see below). New environment variables are listed in `.env.example`.

### Security
- Rate limits now see the real visitor IP behind nginx (`NOVA_TRUSTED_PROXY_COUNT`, reads `X-Forwarded-For`
  from the end, never trusts client-supplied entries). Previously all visitors shared one bucket: the contact form
  allowed 5 messages per hour for the whole site and one attacker could lock any account out.
- Settings are secure by default: `DJANGO_DEBUG` now defaults to off (`make run` / `make test` turn it on locally).
  HSTS defaults to one hour when a trusted HTTPS proxy is declared; `/healthz/` is exempt from the SSL redirect.
- Container health check sends a valid `Host` header (`scripts/healthcheck.py`) instead of failing on `ALLOWED_HOSTS`.
- nginx: `server_tokens off`; uploaded media is served with `nosniff` and a restrictive CSP.
- Customer follow-ups on a ticket are rate-limited per ticket (`NOVA_CONTACT_REPLY_MAX_PER_HOUR`).

### UI / UX
- Checkout: the city is now a list that only shows the cities of the chosen province (all 31 provinces, `website/iran_geo.py`).
  The server also checks that the city belongs to the province. Without JavaScript the list falls back to cities grouped by province.
- Support page rebuilt as a messenger (`templates/shop/contact.html`, `statics/css/support.css`, `statics/js/support-chat.js`):
  agent header, purple customer bubbles / grey support bubbles with seen ticks and «امروز، ۱۰:۲۵» times, a single message bar
  (Enter to send, emoji picker, auto-growing field, draft saved per conversation). An open ticket gets a reply bar;
  otherwise the bar creates a new request with topic chips. The newest 30 conversations are shown (not the oldest).
- Standard sizing: 16px body text, small text raised across the stylesheet (admin screens untouched), 48px form controls
  (16px text, so iOS no longer zooms on focus), 44px touch targets, clearer focus and error states, sticky checkout summary.
- Removed the unused old chat CSS and repaired three rules that were broken by a stray `\n`.

### Changed
- Support tickets: all writes moved to `website/services/support.py`. The duplicated `support_reply` text and the
  `admin_note` blob were replaced by `ContactReply` messages plus `TicketNote` (author, time) and an append-only
  `TicketEvent` audit trail. Added assignee, "mine / unassigned" filters, and a private, unguessable ticket link
  for signed-out customers. Existing notes and replies are migrated (migrations 0026 → 0028).
- Owner inbox counts use one aggregate query; reply bodies are only searched for queries of 3+ characters.
- `operations_management` split into small action handlers (no more `;`-chained one-liners).
- Ruff now also enforces import placement and statement pitfalls (`E4`, `E7`); coverage has a minimum (`fail_under`).
- CI: `check --deploy` with production settings, advisory `pip-audit`. `make lock` / `make audit` added.

### Added
- `scheduler` service in `docker-compose.yml` that cancels unpaid orders after `NOVA_UNPAID_ORDER_MINUTES`
  (default 30) and releases their stock; abandoned checkouts used to hold inventory forever.
- Stocked showcase catalogue (`seed_nova_showcase`), expanded home page, mobile tab bar and single stylesheet
  `statics/css/app.css` (earlier unreleased work, see git history for details).
- Real contact page (`/website/contact/`) with validated form, honeypot, rate limit and optional e-mail notification.
- Redis service so login/reset throttling is shared across Gunicorn workers; `NOVA_NEAR_CITIES` setting;
  concurrency test for the last-pair race (PostgreSQL) and a coverage report in CI.

### Fixed
- Internal notes were joined with a literal `\n` instead of a newline.
- The owner inbox template printed a stray `\n` above the filters.
- Adding an expense with an invalid date, or shipping/expense amounts typed with Persian digits, raised an error
  or was rejected; they are now parsed and validated.
- Unused imports and one-line compound statements that violated the lint rules were cleaned up.
- Unknown `/info/<slug>/` returns 404 instead of the About page.
- Production Docker image now serves static files (WhiteNoise) and media (nginx); previously both returned 404 when `DEBUG=0`.
- `TEMPLATES['DIRS']` used a cwd-relative path; it is now `BASE_DIR / 'templates'`.
- Quick-order endpoint is protected by a one-time token like the cart checkout (separate session key per form).
- API: re-using an `Idempotency-Key` with a different body now returns `409` instead of silently replaying the old order.
- Test suite: checkout tests now send the (required) destination city.


- Redis service in `docker-compose.yml` so login/reset throttling is shared across Gunicorn workers.
- `NOVA_NEAR_CITIES` setting (near-city shipping zone no longer hard-coded in the checkout service).
- Concurrency test for the last-pair race (runs on PostgreSQL), coverage report in CI.


- Seven unused stylesheets (`style`, `premium`, `storefront`, `ux`, `ops`, `auth`, `admin-nova`); only `nova.css` is loaded.


### Earlier fixes in this release
- Production Docker image now serves static files (WhiteNoise) and media (nginx); previously both returned 404 when `DEBUG=0`.
- `TEMPLATES['DIRS']` used a cwd-relative path; it is now `BASE_DIR / 'templates'`.
- Quick-order endpoint is protected by a one-time token like the cart checkout (separate session key per form).
- API: re-using an `Idempotency-Key` with a different body now returns `409` instead of silently replaying the old order.
- Test suite: checkout tests now send the (required) destination city.

### Removed
- Seven unused stylesheets and `nova.css`, `nova-pro.css`, `filters.css`, `admin.css`; only `app.css` is loaded.
- Self-assessment and duplicate change-log files from the repository root.

## 2.0 — commerce additions

New schema changes are in migrations `0012`, `0013`, and `0014`. Apply them with `python manage.py migrate`. The public store, account, operations, and Django admin templates now use the unified `statics/css/app.css` stylesheet.

## 2.0.1 — migration notes

Run `python manage.py migrate` after updating. Migrations `0015`–`0017` convert loyalty history to a multi-entry ledger, add controlled return processing metadata, validate non-negative money values, and add the `refunded` payment state. The current return workflow is whole-order only; partial item returns and automated gateway refunds are not implemented.

