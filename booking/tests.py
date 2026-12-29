from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserPreference

from .forms import BookingForm
from .models import Booking, Hotel, Review, Room
from .services.recommendation import HotelRecommendationService


def make_hotel(name, city, area, hotel_type="mid_range", amenities=None, star=3, avg=3.0):
    return Hotel.objects.create(
        name=name,
        description=f"{name} in {area}, {city}",
        hotel_type=hotel_type,
        city=city,
        area=area,
        address=f"1 {area} Road, {city}",
        amenities=amenities or ["wifi"],
        star_rating=star,
        average_rating=Decimal(str(avg)),
        contact_phone="+91-0000000000",
        contact_email="info@example.com",
    )


def make_room(hotel, number="101", capacity=2, price="2500.00"):
    return Room.objects.create(
        hotel=hotel,
        room_type="double",
        room_number=number,
        capacity=capacity,
        price_per_night=Decimal(price),
    )


class RecommendationServiceTests(TestCase):
    """The hybrid recommender: content + collaborative (SVD) + location."""

    @classmethod
    def setUpTestData(cls):
        cls.goa_resort = make_hotel(
            "Ocean Resort Calangute", "Goa", "Calangute", "resort",
            ["wifi", "pool", "spa", "beach_access"], star=5, avg=4.0,
        )
        cls.goa_budget = make_hotel(
            "Budget Inn Panaji", "Goa", "Panaji", "budget", ["wifi", "parking"], star=2, avg=3.0,
        )
        cls.delhi_business = make_hotel(
            "City Suites Aerocity", "Delhi", "Aerocity", "mid_range",
            ["wifi", "business_center", "gym"], star=4, avg=4.5,
        )
        cls.service = HotelRecommendationService()

    def test_weights_sum_to_one(self):
        s = self.service
        total = s.CONTENT_WEIGHT + s.COLLABORATIVE_WEIGHT + s.LOCATION_WEIGHT
        self.assertAlmostEqual(total, 1.0)

    def test_anonymous_user_gets_popularity_ranking(self):
        recs = list(self.service.get_recommendations(user=None, limit=10))
        # No personal signal, so highest average rating first.
        self.assertEqual(recs[0], self.delhi_business)
        self.assertEqual(len(recs), 3)

    def test_city_filter_with_no_match_returns_nothing(self):
        recs = self.service.get_recommendations(user=None, city="Atlantis")
        self.assertEqual(list(recs), [])

    def test_content_and_location_follow_user_preferences(self):
        user = User.objects.create_user("beachgoer", password="pw-for-tests-1")
        UserPreference.objects.create(
            user=user, locations=["Goa", "Calangute"], amenities=["pool", "spa", "beach_access"]
        )
        recs = self.service.get_recommendations(user=user, limit=3)
        self.assertEqual(recs[0], self.goa_resort)
        # The business hotel in another city matches neither preference.
        self.assertEqual(recs[-1], self.delhi_business)

    def test_content_scores_are_cosine_similarities(self):
        user = User.objects.create_user("scorer", password="pw-for-tests-1")
        pref = UserPreference.objects.create(user=user, locations=["Goa"], amenities=["pool"])
        scores = self.service._content_based_filtering(
            user, Hotel.objects.all(), pref, city=None, area=None, guests=2
        )
        self.assertEqual(set(scores), {h.id for h in Hotel.objects.all()})
        for value in scores.values():
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0 + 1e-9)

    def test_collaborative_filtering_skipped_without_enough_ratings(self):
        user = User.objects.create_user("newcomer", password="pw-for-tests-1")
        self.assertEqual(self.service._collaborative_filtering(user, Hotel.objects.all()), {})

    def test_collaborative_filtering_scores_every_hotel_once_trained(self):
        # 12 users x 3 hotels = 36 ratings, comfortably above MIN_RATINGS_FOR_SVD.
        hotels = [self.goa_resort, self.goa_budget, self.delhi_business]
        for i in range(12):
            u = User.objects.create_user(f"rater{i}", password="pw-for-tests-1")
            for h, rating in zip(hotels, (5, 2, 4) if i % 2 else (4, 1, 5)):
                Review.objects.create(user=u, hotel=h, rating=rating, title="t", comment="c")

        target = User.objects.get(username="rater0")
        scores = self.service._collaborative_filtering(target, Hotel.objects.all())

        self.assertEqual(set(scores), {h.id for h in hotels})
        for value in scores.values():
            self.assertGreaterEqual(value, 0.2)  # 1/5, the bottom of the rating scale
            self.assertLessEqual(value, 1.0)
        # SVD should learn that the budget hotel is rated lowest across the board.
        self.assertEqual(min(scores, key=scores.get), self.goa_budget.id)

    def test_service_holds_no_fitted_state(self):
        # Requests share one module-level instance, so fitting must not mutate it.
        user = User.objects.create_user("stateless", password="pw-for-tests-1")
        before = dict(vars(self.service))
        self.service.get_recommendations(user=user, limit=3)
        self.assertEqual(vars(self.service), before)


class BookingOverlapTests(TestCase):
    """A room can't be double-booked; check-out day is exclusive."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("guest", password="pw-for-tests-1")
        cls.hotel = make_hotel("Garden Stay Koramangala", "Bangalore", "Koramangala")
        cls.room = make_room(cls.hotel)
        cls.start = date.today() + timedelta(days=10)

    def book(self, offset, nights, status="pending"):
        return Booking.objects.create(
            user=self.user, hotel=self.hotel, room=self.room,
            check_in_date=self.start + timedelta(days=offset),
            check_out_date=self.start + timedelta(days=offset + nights),
            guests=2, total_amount=Decimal("5000.00"), booking_status=status,
        )

    def form(self, offset, nights, guests=2):
        return BookingForm(
            data={
                "check_in_date": self.start + timedelta(days=offset),
                "check_out_date": self.start + timedelta(days=offset + nights),
                "guests": guests,
                "special_requests": "",
            },
            room=self.room,
        )

    def test_overlapping_dates_are_rejected(self):
        self.book(0, 3)
        form = self.form(1, 3)
        self.assertFalse(form.is_valid())
        self.assertIn("already booked", str(form.errors))

    def test_back_to_back_stays_are_allowed(self):
        self.book(0, 3)
        self.assertTrue(self.form(3, 2).is_valid())

    def test_cancelled_booking_frees_the_room(self):
        self.book(0, 3, status="cancelled")
        self.assertTrue(self.form(0, 3).is_valid())

    def test_guest_count_above_capacity_is_rejected(self):
        self.assertFalse(self.form(0, 1, guests=5).is_valid())


class ViewTests(TestCase):
    """Pages that were broken before the Dec 2026 tidy-up."""

    @classmethod
    def setUpTestData(cls):
        cls.password = "pw-for-tests-1"
        cls.user = User.objects.create_user("viewer", password=cls.password)
        cls.hotel = make_hotel("Heritage Manor C-Scheme", "Jaipur", "C-Scheme")
        cls.room = make_room(cls.hotel)

    def test_login_redirects_somewhere_real(self):
        UserPreference.objects.create(user=self.user)
        resp = self.client.post(
            reverse("login"), {"username": "viewer", "password": self.password}
        )
        # 'home' itself redirects on to the search page.
        self.assertRedirects(resp, reverse("home"), target_status_code=302)

    def test_first_login_goes_to_preferences(self):
        resp = self.client.post(
            reverse("login"), {"username": "viewer", "password": self.password}
        )
        self.assertRedirects(resp, reverse("user_preferences"))

    def test_preferences_require_login(self):
        resp = self.client.get(reverse("user_preferences"))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].startswith(reverse("login")))

    def test_recommended_page_renders(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("booking:recommended_hotels"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Recommended for You")

    def test_cancel_booking_confirm_then_cancel(self):
        self.client.force_login(self.user)
        booking = Booking.objects.create(
            user=self.user, hotel=self.hotel, room=self.room,
            check_in_date=date.today() + timedelta(days=7),
            check_out_date=date.today() + timedelta(days=9),
            guests=2, total_amount=Decimal("5000.00"),
        )
        url = reverse("booking:cancel_booking", args=[booking.id])

        confirm = self.client.get(url)
        self.assertEqual(confirm.status_code, 200)
        self.assertContains(confirm, booking.booking_reference)

        self.client.post(url)
        booking.refresh_from_db()
        self.assertEqual(booking.booking_status, "cancelled")

    def test_cannot_cancel_someone_elses_booking(self):
        other = User.objects.create_user("other", password=self.password)
        booking = Booking.objects.create(
            user=other, hotel=self.hotel, room=self.room,
            check_in_date=date.today() + timedelta(days=7),
            check_out_date=date.today() + timedelta(days=9),
            guests=2, total_amount=Decimal("5000.00"),
        )
        self.client.force_login(self.user)
        resp = self.client.post(reverse("booking:cancel_booking", args=[booking.id]))
        self.assertEqual(resp.status_code, 404)

    def test_results_page_survives_a_malformed_query_string(self):
        # Search history is best-effort; bad dates, guests or prices in the URL
        # must not turn the results page into a 500.
        self.client.force_login(self.user)
        resp = self.client.get(
            reverse("booking:hotel_list"),
            {"city": "Jaipur", "check_in_date": "2026-13-45", "min_price": "abc"},
        )
        self.assertEqual(resp.status_code, 200)

    def test_public_pages_render(self):
        for name, args in [
            ("booking:search", []),
            ("booking:hotel_list", []),
            ("booking:hotel_detail", [self.hotel.id]),
        ]:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200)
