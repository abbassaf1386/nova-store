# NOVA Store

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Django-5.2-092E20?style=for-the-badge&logo=django&logoColor=white" alt="Django">
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Redis-Cache%20%26%20Throttling-DC382D?style=for-the-badge&logo=redis&logoColor=white" alt="Redis">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
</p>

<p align="center">
  <strong>A Modern, Secure & Business-Oriented E-Commerce Platform</strong>
</p>

<p align="center">
  A Persian RTL footwear marketplace engineered with Django, PostgreSQL, and a production-oriented architecture.
</p>

<p align="center">
  <a href="README.fa.md">فارسی</a> ·
  <a href="#features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#security">Security</a>
</p>

---

## Overview

**NOVA Store** is a full-featured footwear e-commerce platform built with Django 5.2 and PostgreSQL 16.

It goes beyond a conventional product catalog by implementing essential e-commerce business workflows, including product variants, inventory management, shopping carts, order processing, online payments, customer accounts, loyalty points, customer support, and an owner dashboard.

The project focuses on building a maintainable backend that handles real business requirements, protects critical operations, and provides a foundation for further development.

### Engineering Highlights

- Business-oriented backend development with Django.
- Relational data management using PostgreSQL.
- Product variants with independent stock management.
- Server-side order and payment validation.
- Zarinpal payment gateway integration.
- Multiple authentication identifiers.
- Redis-backed shared login throttling.
- Automated handling of unpaid orders.
- Docker Compose-based service orchestration.
- Security-conscious configuration and deployment.

## Features

### Product & Catalog Management

- Product catalog and category management.
- Brand management.
- Multiple sizes and colors per product.
- Variant-level inventory management.
- Product pricing and image management.
- Detailed product pages.
- Stock availability tracking.

### Shopping Cart & Order Management

- Shopping cart functionality.
- Product variant selection.
- Quantity management.
- Server-side price calculation.
- Stock validation during order processing.
- Order lifecycle management.
- Automated handling of unpaid orders.
- Inventory release for expired unpaid orders.

### Payment Processing

Integrated with the **Zarinpal payment gateway**.

- Payment request creation.
- Order-to-payment association.
- Sandbox and production configuration.
- Server-side payment verification.
- Server-controlled payment amounts.
- Payment result validation.

### Authentication & Customer Accounts

Customers can authenticate using:

- Username
- Email address
- Phone number

Additional functionality:

- Customer account management.
- Login throttling.
- Password reset protection.
- Session security.

### Customer Engagement

| Module | Capabilities |
|---|---|
| Wishlist | Save and manage favorite products |
| Reviews | Product feedback and ratings |
| Support Tickets | Customer support requests |
| Restock Alerts | Requests for out-of-stock products |
| Loyalty Points | Customer loyalty point management |

### Owner Dashboard

A dedicated management interface is available at:

`/website/ops/`

Access is restricted to authorized superusers.

The dashboard provides an administrative interface for managing store operations.

### JSON API

The project includes JSON-based endpoints for application functionality and data exchange.

## Architecture & Technology Stack

NOVA combines Django's application framework with dedicated infrastructure services.

| Technology | Purpose |
|---|---|
| Python 3.12+ | Core programming language |
| Django 5.2 | Backend framework |
| PostgreSQL 16 | Primary relational database |
| Redis | Shared login throttling |
| JSON | Application data exchange |
| Gunicorn | WSGI application server |
| WhiteNoise | Static file serving |
| Nginx | Reverse proxy and web server |
| Docker Compose | Infrastructure orchestration |

### Infrastructure Overview

The production-oriented Docker Compose environment consists of five services:

| Service | Responsibility |
|---|---|
| `db` | PostgreSQL database |
| `redis` | Redis infrastructure |
| `web` | Django application served by Gunicorn |
| `scheduler` | Unpaid order cancellation and inventory release |
| `nginx` | Incoming HTTP/HTTPS traffic management |

### Request Flow

```text
              Client
                |
                v
              Nginx
                |
                v
         Gunicorn / Django
                |
        +-------+-------+
        |       |       |
        v       v       v
    PostgreSQL Redis  Media
        |
        v
    Store Data

       Scheduler
           |
           v
    Order & Inventory
       Management
```

## Security

Security is treated as an essential part of the application rather than an afterthought.

Implemented security-related mechanisms include:

- Debug mode disabled by default.
- HTTPS and HSTS configuration support.
- HttpOnly and SameSite cookie settings.
- CSRF protection for forms.
- Login and password-reset throttling.
- Image upload validation.
- File type, size, and content validation.
- Server-side payment amount calculation.
- Payment verification.
- Environment-based configuration for sensitive settings.

**Important:** Never commit `.env` files, database credentials, private keys, payment credentials, certificates, or production database dumps.

## Database & Data Management

PostgreSQL 16 is used as the primary database.

Django ORM and migrations provide the foundation for managing relational application data and evolving the database schema.

The application manages several interconnected business domains:

- Products and product variants.
- Categories and brands.
- Customers and accounts.
- Shopping carts and orders.
- Payment-related records.
- Reviews and wishlists.
- Support requests.
- Loyalty points.
- Inventory and restock requests.

## Media & Product Images

The project uses Django media storage for product images.

The bundled demonstration catalog contains 20 sample products with illustrative images.

These images and sample prices are demonstration data, not official manufacturer assets or verified commercial listings.

Replace demonstration content with authorized product information and images before commercial use.

## Installation

### Requirements

- Python 3.12+
- Docker
- Docker Compose
- Git

### 1. Clone the repository

```bash
git clone https://github.com/abbassaf1386/nova_store.git
cd nova_store
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

**Windows PowerShell**

```powershell
.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
source .venv/bin/activate
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

Configure the database password and other required environment variables.

### 4. Install dependencies

```bash
make install
```

### 5. Start PostgreSQL

```bash
make db
```

The database is configured to be accessible at:

`127.0.0.1:5432`

### 6. Configure database connection

Set the following environment variables.

**Linux / macOS**

```bash
export DJANGO_DEBUG=1
export DB_HOST=127.0.0.1
export DB_NAME=nova_store
export DB_USER=nova
export DB_PASSWORD=YOUR_DATABASE_PASSWORD
```

**Windows PowerShell**

```powershell
$env:DJANGO_DEBUG="1"
$env:DB_HOST="127.0.0.1"
$env:DB_NAME="nova_store"
$env:DB_USER="nova"
$env:DB_PASSWORD="YOUR_DATABASE_PASSWORD"
```

### 7. Apply migrations

```bash
make migrate
```

### 8. Import demonstration products

```bash
python manage.py import_real_shoe_catalogue
```

### 9. Create an administrator

```bash
python manage.py createsuperuser
```

### 10. Run the application

```bash
make run
```

Application URL:

`http://127.0.0.1:8000`

## Quality Assurance & Development Commands

The project provides dedicated commands for development checks and quality control.

| Command | Description |
|---|---|
| `make test` | Run automated tests |
| `make lint` | Run Ruff code checks |
| `make check` | Run Django system checks and migration checks |
| `make security` | Inspect security configuration |

The test command requires the PostgreSQL service and the corresponding database environment variables.

## Production Deployment

NOVA includes a Docker Compose deployment configuration.

### Configure production environment

```bash
cp .env.example .env
```

Configure the required production variables:

```env
DJANGO_SECRET_KEY=YOUR_SECRET_KEY
DB_PASSWORD=YOUR_DATABASE_PASSWORD
DJANGO_ALLOWED_HOSTS=shop.example.com
ZARINPAL_MERCHANT_ID=YOUR_MERCHANT_ID
ZARINPAL_SANDBOX=0
```

### Build and start services

```bash
docker compose up -d --build
```

### HTTPS Configuration

For public HTTPS deployment, configure:

```env
DJANGO_HTTPS=1
DJANGO_BEHIND_HTTPS_PROXY=1
DJANGO_CSRF_TRUSTED_ORIGINS=https://shop.example.com
NOVA_NGINX_CONF=nginx.https.conf
NOVA_CERTS_DIR=/etc/letsencrypt
```

### Health Check

Application health endpoint:

`/healthz/`

### Database Backups

Backup script:

```bash
scripts/backup_postgres.sh
```

The `nova_media` Docker volume should also be backed up separately.

## Project Configuration & Documentation

| File | Description |
|---|---|
| `.env.example` | Environment configuration template |
| `README.md` | English documentation |
| `README.fa.md` | Persian documentation |
| `SECURITY.md` | Security vulnerability reporting |
| `LICENSE` | MIT License |
| `docker-compose.yml` | Service orchestration |
| `Makefile` | Development and management commands |

## Project Scope

NOVA demonstrates the implementation of several important backend engineering concepts:

- Relational database design.
- Business logic implementation.
- E-commerce order workflows.
- Inventory management.
- Payment gateway integration.
- Authentication and authorization.
- Application security.
- Background scheduled operations.
- Containerized deployment.
- Maintainable application configuration.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.

---

<p align="center">
  <strong>NOVA STORE</strong>
  <br>
  Engineered with Python & Django.
  <br>
  Built around real e-commerce workflows.
</p>
