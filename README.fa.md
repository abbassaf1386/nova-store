# فروشگاه NOVA

فروشگاه اینترنتی کفش (فارسی و راست‌به‌چپ) با **Django 5.2** و **PostgreSQL**.
کاتالوگ با سایز/رنگ/موجودی، سبد خرید و پرداخت، پرداخت آنلاین زرین‌پال، حساب کاربری (ورود با نام کاربری، ایمیل یا موبایل)،
نظرات، علاقه‌مندی‌ها، تیکت پشتیبانی، اطلاع‌رسانی موجودی، امتیاز وفاداری، API و داشبورد مدیریت.

[English](README.md)

## راه‌اندازی برای توسعه

پیش‌نیاز: Python 3.12+ و Docker (برای PostgreSQL).

```bash
cp .env.example .env            # مقدار DB_PASSWORD را بگذارید
python -m venv .venv && source .venv/bin/activate
make install
make db                         # PostgreSQL در Docker
export DJANGO_DEBUG=1 DB_HOST=127.0.0.1 DB_NAME=nova_store DB_USER=nova DB_PASSWORD=<همان رمز .env>
make migrate
python manage.py import_real_shoe_catalogue   # ۲۰ محصول نمونه
python manage.py createsuperuser              # حساب مدیر فروشگاه
make run                        # http://127.0.0.1:8000
```

داشبورد مدیر: `/website/ops/` — فقط برای superuser.

## تست

```bash
make test     # نیاز به PostgreSQL
make lint
make check
```

## استقرار (Docker Compose)

```bash
cp .env.example .env     # DJANGO_SECRET_KEY, DB_PASSWORD, DJANGO_ALLOWED_HOSTS, ZARINPAL_MERCHANT_ID ...
docker compose up -d --build
```

برای سایت عمومی با HTTPS در `.env` بگذارید: `DJANGO_HTTPS=1`، `DJANGO_BEHIND_HTTPS_PROXY=1`،
`DJANGO_CSRF_TRUSTED_ORIGINS=https://دامنه-شما`، `NOVA_NGINX_CONF=nginx.https.conf`.
پشتیبان‌گیری: `scripts/backup_postgres.sh` (پوشه‌ی مدیا را هم جدا نگه دارید).

## نکات مهم

- فایل `.env`، بکاپ دیتابیس و گواهی‌ها را هرگز در گیت نگذارید.
- کاتالوگ همراه پروژه **داده‌ی نمایشی** است (قیمت نمونه و تصاویر تصویرسازی‌شده، نه عکس رسمی برندها).
  قبل از فروش واقعی، محصولات و عکس‌های خودتان را جایگزین کنید و از مجاز بودن استفاده از نام برند و تصاویر مطمئن شوید.

## مجوز

[MIT](LICENSE)
