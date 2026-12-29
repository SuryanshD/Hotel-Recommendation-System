# Running with Docker

```bash
cp .env.example .env        # set SECRET_KEY in .env
docker compose up --build
```

- <http://localhost>: through nginx, which serves static files
- <http://localhost:8000>: the Django app directly

On first start, `docker/entrypoint.sh` applies migrations and, if the database is empty,
generates sample hotels (`SAMPLE_HOTELS`, default 200). SQLite is stored in the `db_data`
volume.

| Task | Command |
|---|---|
| Create an admin user | `docker compose exec web python manage.py createsuperuser` |
| Run the tests | `docker compose exec web sh -c 'SECRET_KEY=test python manage.py test'` |
| Reset all data | `docker compose down -v` |

This setup uses Django's development server and is meant for local use only.
