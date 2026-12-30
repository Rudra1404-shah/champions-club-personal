from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Plan(models.Model):
    """Gold / Silver / Junior: what a membership entitles you to."""

    class Tier(models.TextChoices):
        GOLD = "gold"
        SILVER = "silver"
        JUNIOR = "junior"

    name = models.CharField(max_length=50, unique=True)
    tier = models.CharField(max_length=10, choices=Tier.choices)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    duration_days = models.PositiveIntegerField(default=365)
    max_age = models.PositiveSmallIntegerField(null=True, blank=True)  # Junior: 17
    # 100 = courts are free for this plan, 0 = pays walk-in rate
    court_discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    shop_discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    bar_discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    max_bookings_per_day = models.PositiveSmallIntegerField(default=2)
    is_active = models.BooleanField(default=True)  # retire old plans without breaking history

    def __str__(self):
        return self.name


class Member(models.Model):
    # Null user = signed up at the desk with no website login yet.
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    member_code = models.CharField(max_length=20, unique=True)  # printed on card / QR for quick lookup
    first_name = models.CharField(max_length=60)
    last_name = models.CharField(max_length=60)
    phone = models.CharField(max_length=20, unique=True)
    email = models.EmailField(blank=True)
    date_of_birth = models.DateField()
    photo = models.ImageField(upload_to="members/", blank=True)
    joined_on = models.DateField(auto_now_add=True)
    notes = models.TextField(blank=True)

    class Meta:
        indexes = [models.Index(fields=["last_name", "first_name"])]

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.member_code})"

    def active_membership(self, on=None):
        """Current membership, or None. Checks the date too, in case the nightly expiry job hasn't run."""
        on = on or timezone.localdate()
        return (self.memberships.filter(status=Membership.Status.ACTIVE, start_date__lte=on, end_date__gte=on)
                .select_related("plan").first())

    def age_on(self, day):
        dob = self.date_of_birth
        return day.year - dob.year - ((day.month, day.day) < (dob.month, dob.day))


class Membership(models.Model):
    """One period of a member on a plan. Renewals and plan changes add a new row, so history is kept."""

    class Status(models.TextChoices):
        ACTIVE = "active"
        EXPIRED = "expired"
        CANCELLED = "cancelled"

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="memberships")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    start_date = models.DateField()
    end_date = models.DateField(db_index=True)  # expiry reminders query this
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    price_paid = models.DecimalField(max_digits=10, decimal_places=2)
    invoice = models.ForeignKey("finance.Invoice", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gt=models.F("start_date")), name="membership_end_after_start"),
            models.UniqueConstraint(fields=["member"], condition=Q(status="active"), name="one_active_membership_per_member"),
        ]
