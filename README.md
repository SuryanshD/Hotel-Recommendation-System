# Hotel Booking Recommendation System

[![CI](https://github.com/SuryanshD/Hotel-Recommendation-System/actions/workflows/ci.yml/badge.svg)](https://github.com/SuryanshD/Hotel-Recommendation-System/actions/workflows/ci.yml)

*Built in May 2025 as a university project; tidied up in December 2026 (bug fixes, tests, CI, Docker, docs). The original commits are untouched.*

A Django web app for searching and booking hotel rooms, with a hybrid recommender that ranks
hotels for each signed-in user. It runs on SQLite with generated sample data (hotels in 20
Indian cities). It's a learning project, not a production service.

![Search page](docs/screenshots/search.jpg)

| Recommended for you | Hotel detail |
|---|---|
| ![Recommendations for a user who prefers Goa, pools and spas](docs/screenshots/recommended.jpg) | ![Hotel detail page](docs/screenshots/hotel-detail.jpg) |

## What it does

- Sign up, sign in, and save preferences: cities, amenities, price range.
- Search by city, area, dates, guests and price. Filter by hotel type, rating and amenities, and sort.
- Book a room. The app rejects stays that overlap an existing booking for that room.
- View and cancel your bookings. Cancellation is refused within 24 hours of check-in.
- Review a hotel (one review per user per hotel). Reviews update the hotel's average rating.
- Get personalised recommendations on the results page, on each hotel page ("similar hotels")
  and at `/booking/recommended/`.

## How the recommender works

The code lives in [`booking/services/recommendation.py`](booking/services/recommendation.py).
For a signed-in user, every candidate hotel gets three scores between 0 and 1, which are combined
into a weighted sum:

| Signal | Weight | How it's computed |
|---|---|---|
| **Content** | 0.40 | A text profile of the user (saved cities and amenities, plus the city, area, type and amenities of hotels they've booked or rated 4+) is compared with each hotel's features using **TF-IDF** and **cosine similarity** (scikit-learn). |
| **Collaborative** | 0.35 | **SVD** matrix factorisation ([scikit-surprise](https://surpriselib.com/)) trained on explicit review ratings plus implicit interactions (each interaction's weight × 3, clipped to 1–5, so a view counts as 3 and a review or booking as 5). It predicts how this user would rate each hotel. It is skipped when there are fewer than 10 ratings, because SVD has too little signal below that. |
| **Location** | 0.25 | TF-IDF + cosine similarity between the hotel's city/area and the places the user has saved, searched for or booked. |

Signed-out users, and any failure in the personalised path, fall back to ranking by average
rating, then booking count, then review count.

The models are fitted per request on the current data. That's fine for a demo-sized dataset.
A real system would train offline and cache the factors.

## Run it

### With Docker

```bash
cp .env.example .env
# put a SECRET_KEY in .env, e.g. the output of:
python3 -c "import secrets; print(secrets.token_urlsafe(50))"

docker compose up --build
```

Open <http://localhost> (through nginx) or <http://localhost:8000> (direct). On first start the
container runs migrations and generates 200 sample hotels (set `SAMPLE_HOTELS` to change that).
The database lives in a Docker volume. `docker compose down -v` resets it.

To create an admin user:

```bash
docker compose exec web python manage.py createsuperuser
```

### Without Docker (Python 3.12)

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # or: poetry install

cp .env.example .env                   # then set SECRET_KEY (see above)
python manage.py migrate
python manage.py generate_sample_data --hotels 200
python manage.py runserver
```

Open <http://localhost:8000>. `scikit-surprise` compiles from source on Python 3.12, so you
need a C compiler (Xcode command-line tools on macOS, `build-essential` on Debian/Ubuntu).

## Tests

```bash
SECRET_KEY=test python manage.py test
```

There are 20 tests covering the recommender (weights, fallback, preference-driven ranking, score
bounds, SVD behaviour, no shared state between requests), the double-booking rules, and the
login, preferences, recommendations, cancellation and search-results pages.

GitHub Actions runs the tests, a check that migrations match the models, and
[ruff](https://docs.astral.sh/ruff/) on every push and pull request
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)). To lint locally:
`ruff check .` (the rules live in `pyproject.toml`).

## Configuration

All settings come from environment variables or `.env`. See [`.env.example`](.env.example).

| Variable | Default | Notes |
|---|---|---|
| `SECRET_KEY` | none (required) | The app won't start without it. |
| `DEBUG` | `False` | Set `True` for local development. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated. |
| `CSRF_TRUSTED_ORIGINS` | empty | Needed when served through a proxy on another origin. |
| `SQLITE_PATH` | `./db.sqlite3` | Docker points this at a volume. |

A note on history: until December 2026, `settings.py` contained a hard-coded Django
`SECRET_KEY`. That key was the development key that `startproject` generates. It was never used
for a deployment, so it hasn't been rotated, and the app no longer reads it.

## Stack

Django 5.2 (LTS) · scikit-learn · scikit-surprise · pandas · Tailwind CSS · WhiteNoise ·
SQLite · Docker + nginx

## Project layout

```
accounts/                  sign-up, login, user preferences
booking/
  models.py                Hotel, Room, Booking, Review, UserInteraction, SearchHistory
  services/recommendation.py   the hybrid recommender
  management/commands/generate_sample_data.py
  tests.py
templates/                 Django templates (Tailwind)
docker/entrypoint.sh       migrate + first-run seeding
```

## Limitations

- Sample data is synthetic (Faker). Hotel photos are random placeholders from
  [Lorem Picsum](https://picsum.photos/), not pictures of the hotels.
- There are no payments. A booking is stored as "pending" and nothing confirms it.
- The Docker setup uses Django's development server. A deployment would need gunicorn (or
  similar), a real database, and HTTPS settings.

The original university submission included two PDF manuals (instructions and operation). They
were moved to a private archive in December 2026 because they described algorithms the code never
implemented. They're still in this repo's git history, and this README describes the code as it is.

## License

[MIT](LICENSE)
