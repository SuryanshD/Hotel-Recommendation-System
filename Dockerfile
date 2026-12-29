FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# scikit-surprise has no wheels for 3.12, so it compiles (needs a C toolchain).
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY . .

# collectstatic needs some SECRET_KEY to import settings; this one is only
# used during the build and never at runtime.
RUN SECRET_KEY=build-only-not-used-at-runtime python manage.py collectstatic --noinput

# The SQLite file lives in a volume so data survives container restarts.
RUN mkdir -p /app/data
ENV SQLITE_PATH=/app/data/db.sqlite3

EXPOSE 8000

# Migrations and sample data run at start-up (see docker/entrypoint.sh), not
# at build time, so the image holds no database.
ENTRYPOINT ["sh", "docker/entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
