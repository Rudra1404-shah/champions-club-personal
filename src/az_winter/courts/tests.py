from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Booking, Court, Sport

T = datetime(2027, 1, 8, 18, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
HOUR = timedelta(hours=1)


class DoubleBookingTest(TestCase):
    def setUp(self):
        self.court = Court.objects.create(name="T1", sport=Sport.objects.create(name="tennis"), walk_in_rate=500)

    def book(self, start, **kw):
        return Booking.objects.create(court=self.court, start=start, end=start + HOUR, guest_name="x", price=0, **kw)

    def test_overlap_rejected_by_database(self):
        self.book(T)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.book(T + timedelta(minutes=30))  # 18:30 overlaps 18:00-19:00

    def test_back_to_back_and_cancelled_allowed(self):
        self.book(T)
        self.book(T + HOUR)  # 19:00 starts when 18:00 ends
        self.book(T - HOUR, status=Booking.Status.CANCELLED)
        self.book(T - HOUR)  # cancelled slot is free again

    def test_slot_must_start_on_half_hour(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.book(T + timedelta(minutes=15))
