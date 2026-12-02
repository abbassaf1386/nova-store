# Contributing

PostgreSQL is required (`make db` starts one in Docker, matching `.env.example`).

```bash
cp .env.example .env     # set DB_HOST=127.0.0.1 and your DB_PASSWORD for local work
make install && make migrate
make test      # full suite (PostgreSQL)
make check     # system check + no missing migration
make lint      # ruff
```

* Business rules go in `website/services/`; views only translate HTTP. Be careful when changing checkout, order states or payments.
* Every behaviour change needs a test; schema changes need a migration (`python manage.py makemigrations`).
* Commit messages: imperative, one logical change (`Add payment grace period to the expiry job`).
