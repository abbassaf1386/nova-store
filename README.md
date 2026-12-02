# NOVA Store

A Persian-language (RTL) online shoe store built with **Django 5.2** and **PostgreSQL**.
Catalogue with sizes/colours/stock, cart and checkout, Zarinpal online payments, customer accounts (login by username, e-mail or phone),
reviews, wishlist, support tickets, restock alerts, loyalty points, a JSON API and an owner dashboard.

[فارسی](README.fa.md)

## Stack

Django 5.2 · PostgreSQL 16 · Redis (shared login throttling) · Gunicorn + WhiteNoise · nginx · Docker Compose

## Quick start (development)

Requirements: Python 3.12+, Docker (for PostgreSQL).

```bash
cp .env.example .env            # set DB_PASSWORD (docker compose reads it for the db service)
python -m venv .venv && source .venv/bin/activate
make install
make db                         # PostgreSQL in Docker (127.0.0.1:5432)
export DJANGO_DEBUG=1 DB_HOST=127.0.0.1 DB_NAME=nova_store DB_USER=nova DB_PASSWORD=<the password from .env>
make migrate
python manage.py import_real_shoe_catalogue   # 20 demo products (images from media/images/catalogue)
python manage.py createsuperuser              # the store owner account
make run                        # http://127.0.0.1:8000
```

Owner dashboard: `/website/ops/` (superusers only). Optional demo customers and orders: `make demo`.

## Tests

```bash
make test       # needs the PostgreSQL above (same exported DB_* variables)
make lint       # ruff
make check      # system check + no missing migration
```

## Production (Docker Compose)

```bash
cp .env.example .env
# set DJANGO_SECRET_KEY, DB_PASSWORD, DJANGO_ALLOWED_HOSTS, ZARINPAL_MERCHANT_ID, ZARINPAL_SANDBOX=0 ...
docker compose up -d --build
```

For a public site over HTTPS set in `.env`:

```
DJANGO_HTTPS=1
DJANGO_BEHIND_HTTPS_PROXY=1
DJANGO_CSRF_TRUSTED_ORIGINS=https://shop.example.com
NOVA_NGINX_CONF=nginx.https.conf
NOVA_CERTS_DIR=/etc/letsencrypt
```

Services: `db` (PostgreSQL), `redis`, `web` (Gunicorn, runs migrations on start), `scheduler` (cancels unpaid orders and releases stock),
`nginx`. Health probe: `/healthz/`. Backups: `scripts/backup_postgres.sh` (also back up the `nova_media` volume).
Check your settings with `make security`.

## Configuration

Every setting is an environment variable; see [`.env.example`](.env.example) for the full list (database, HTTPS, e-mail,
payment gateway, shipping fees, store contact details).

## Security notes

Secure by default: debug off, HTTPS/HSTS switch, HttpOnly + SameSite cookies, throttled logins and password resets,
CSRF on every form, validated image uploads (type, size, real content), server-side payment amounts and verification.
Never commit `.env`, database dumps or certificates. Report vulnerabilities as described in [SECURITY.md](SECURITY.md).

## Product catalogue and images

The bundled catalogue is **demo data**: sample prices and original illustrative images, not manufacturer photos.
Replace it with your real products and photos (owner dashboard → products) before selling, and make sure you are
allowed to use any brand names and images you add.

## License

[MIT](LICENSE)
