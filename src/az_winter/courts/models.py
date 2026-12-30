from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models
from django.db.models import Func, Q


class Sport(models.Model):
    name = models.CharField(max_length=30, unique=True)  # tennis, cricket, padel, badminton

    def __str__(self):
        return self.name


class Court(models.Model):
    name = models.CharField(max_length=50, unique=True)
    sport = models.ForeignKey(Sport, on_delete=models.PROTECT, related_name="courts")
    walk_in_rate = models.DecimalField(max_digits=8, decimal_places=2)  # per 1-hour session
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class TsTzRange(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class Booking(models.Model):
    """One court for one hour. A SOCIAL booking is one slot shared by many participants."""

    class Kind(models.TextChoices):
        REGULAR = "regular"
        SOCIAL = "social"  # Friday social play
        TRIAL = "trial"  # trial session for a lead from the website

    class Status(models.TextChoices):
        CONFIRMED = "confirmed"
        CANCELLED = "cancelled"
        COMPLETED = "completed"
        NO_SHOW = "no_show"

    class Channel(models.TextChoices):
        DESK = "desk"
        PHONE = "phone"
        ONLINE = "online"

    court = models.ForeignKey(Court, on_delete=models.PROTECT, related_name="bookings")
    start = models.DateTimeField()
    end = models.DateTimeField()
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.REGULAR)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED)
    channel = models.CharField(max_length=10, choices=Channel.choices, default=Channel.DESK)
    # Exactly one of member / guest_name identifies who booked.
    member = models.ForeignKey("members.Member", null=True, blank=True, on_delete=models.PROTECT, related_name="bookings")
    guest_name = models.CharField(max_length=120, blank=True)
    guest_phone = models.CharField(max_length=20, blank=True)
    lead = models.ForeignKey("crm.Lead", null=True, blank=True, on_delete=models.SET_NULL)
    price = models.DecimalField(max_digits=8, decimal_places=2)  # snapshot after plan discount
    invoice = models.ForeignKey("finance.Invoice", null=True, blank=True, on_delete=models.SET_NULL)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["member", "start"])]  # "max 2 per day" check
        constraints = [
            models.CheckConstraint(condition=Q(end__gt=models.F("start")), name="booking_end_after_start"),
            # Slots start on :00 or :30.
            models.CheckConstraint(
                condition=Q(start__minute__in=[0, 30], start__second=0),
                name="booking_starts_on_half_hour",
            ),
            models.CheckConstraint(
                condition=Q(kind="social") | Q(member__isnull=False) | ~Q(guest_name=""),
                name="booking_has_owner",
            ),
            # The core rule: no two live bookings overlap on the same court (enforced by Postgres).
            ExclusionConstraint(
                name="no_double_booking",
                expressions=[
                    ("court", RangeOperators.EQUAL),
                    (TsTzRange("start", "end"), RangeOperators.OVERLAPS),
                ],
                condition=Q(status="confirmed"),
            ),
        ]


class BookingParticipant(models.Model):
    """Players in a social booking (and optional partners in a regular one)."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="participants")
    member = models.ForeignKey("members.Member", null=True, blank=True, on_delete=models.PROTECT)
    guest_name = models.CharField(max_length=120, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["booking", "member"], name="member_once_per_booking"),
        ]
