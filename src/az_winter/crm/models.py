from django.conf import settings
from django.db import models


class Lead(models.Model):
    """A website / phone enquiry that must not vanish."""

    class Source(models.TextChoices):
        WEBSITE = "website"
        PHONE = "phone"
        WALK_IN = "walk_in"
        REFERRAL = "referral"

    class Status(models.TextChoices):
        NEW = "new"
        CONTACTED = "contacted"
        TRIAL = "trial"
        QUOTED = "quoted"
        WON = "won"
        LOST = "lost"

    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    sport = models.ForeignKey("courts.Sport", null=True, blank=True, on_delete=models.SET_NULL)
    message = models.TextField(blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.WEBSITE)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW, db_index=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    next_follow_up = models.DateField(null=True, blank=True, db_index=True)
    converted_member = models.OneToOneField("members.Member", null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class LeadNote(models.Model):
    """Follow-up log: calls, messages, visits."""

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class Quote(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft"
        SENT = "sent"
        ACCEPTED = "accepted"
        REJECTED = "rejected"

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="quotes")
    plan = models.ForeignKey("members.Plan", on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    valid_until = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    sent_at = models.DateTimeField(null=True, blank=True)
