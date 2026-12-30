"""All money in one place: every sale (court, shop, bar, membership, business client) becomes an
Invoice; every rupee received is a Payment against one; every rupee owed out is an Expense."""

from django.conf import settings
from django.db import models
from django.db.models import Q


class BusinessClient(models.Model):
    """Companies/schools that book in bulk and are invoiced monthly."""

    name = models.CharField(max_length=150, unique=True)
    gstin = models.CharField(max_length=15, blank=True)
    contact_name = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Invoice(models.Model):
    class Source(models.TextChoices):
        MEMBERSHIP = "membership"
        COURT = "court"
        SHOP = "shop"
        BAR = "bar"
        BUSINESS = "business"
        OTHER = "other"

    class Status(models.TextChoices):
        DRAFT = "draft"
        ISSUED = "issued"
        PAID = "paid"
        VOID = "void"

    number = models.CharField(max_length=30, unique=True)
    source = models.CharField(max_length=12, choices=Source.choices, db_index=True)  # "earned from where"
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    member = models.ForeignKey("members.Member", null=True, blank=True, on_delete=models.PROTECT, related_name="invoices")
    business_client = models.ForeignKey(BusinessClient, null=True, blank=True, on_delete=models.PROTECT, related_name="invoices")
    customer_name = models.CharField(max_length=150, blank=True)  # walk-ins
    issued_on = models.DateField(db_index=True)
    due_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.number


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    description = models.CharField(max_length=200)
    qty = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_rate_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)  # tax report sums this


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "cash"
        CARD = "card"
        UPI = "upi"
        ONLINE = "online"

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=10, choices=Method.choices)
    reference = models.CharField(max_length=100, blank=True)  # UPI txn id / card auth code
    paid_at = models.DateTimeField(db_index=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="payment_positive")]


class Expense(models.Model):
    """What the club owes: suppliers, utilities, taxes, payroll."""

    class Category(models.TextChoices):
        SUPPLIER = "supplier"
        PAYROLL = "payroll"
        UTILITY = "utility"
        TAX = "tax"
        MAINTENANCE = "maintenance"
        OTHER = "other"

    category = models.CharField(max_length=12, choices=Category.choices)
    payee = models.CharField(max_length=150)
    description = models.CharField(max_length=200, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    due_on = models.DateField(db_index=True)
    paid_on = models.DateField(null=True, blank=True)  # null = still owed
    method = models.CharField(max_length=10, choices=Payment.Method.choices, blank=True)
