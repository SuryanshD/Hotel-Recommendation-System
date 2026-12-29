#!/bin/sh
set -e

python manage.py migrate --noinput

# Seed sample hotels the first time only (an empty database).
# Exit status, not printed output, carries the answer: 0 = empty, 1 = has data.
if python -c "
import django, os, sys
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'hotel_booking_recommendation.settings')
django.setup()
from booking.models import Hotel
sys.exit(1 if Hotel.objects.exists() else 0)
"; then
    python manage.py generate_sample_data --hotels "${SAMPLE_HOTELS:-200}"
fi

exec "$@"
