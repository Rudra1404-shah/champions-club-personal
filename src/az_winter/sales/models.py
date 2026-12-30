"""Shop and bar share one model set: same products table ("same shelf"), same order flow."""

from django.conf import settings
from django.db import models
from django.db.models import Q


class Department(models.TextChoices):
    SHOP = "shop"
    BAR = "bar"


class Category(models.Model):
    name = models.CharField(max_length=50, unique=True)  # rackets, balls, shoes, apparel, food, drinks...
    department = models.CharField(max_length=10, choices=Department.choices)

    class Meta:
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Product(models.Model):
    sku = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    tax_rate_pct = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    # Cooked food is not stocked; rackets and bottled drinks are.
    track_stock = models.BooleanField(default=True)
    stock_qty = models.IntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    is_online = models.BooleanField(default=True)  # visible in the web shop
    is_active = models.BooleanField(default=True)
    image = models.ImageField(upload_to="products/", blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(stock_qty__gte=0), name="stock_not_negative")]

    def __str__(self):
        return self.name


class BarTable(models.Model):
    label = models.CharField(max_length=20, unique=True)
    seats = models.PositiveSmallIntegerField(default=4)

    def __str__(self):
        return self.label


class Order(models.Model):
    class Channel(models.TextChoices):
        COUNTER = "counter"
        ONLINE = "online"

    class Fulfilment(models.TextChoices):
        IMMEDIATE = "immediate"  # handed over at counter / served at table
        PICKUP = "pickup"
        DELIVERY = "delivery"

    class Status(models.TextChoices):
        OPEN = "open"  # bar tab still running, or cart not yet placed
        PLACED = "placed"
        READY = "ready"  # ready for pickup / out for delivery
        COMPLETED = "completed"
        CANCELLED = "cancelled"

    department = models.CharField(max_length=10, choices=Department.choices)
    channel = models.CharField(max_length=10, choices=Channel.choices, default=Channel.COUNTER)
    fulfilment = models.CharField(max_length=10, choices=Fulfilment.choices, default=Fulfilment.IMMEDIATE)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    member = models.ForeignKey("members.Member", null=True, blank=True, on_delete=models.PROTECT, related_name="orders")
    guest_name = models.CharField(max_length=120, blank=True)
    table = models.ForeignKey(BarTable, null=True, blank=True, on_delete=models.SET_NULL)
    delivery_address = models.TextField(blank=True)
    shift = models.ForeignKey("hr.Shift", null=True, blank=True, on_delete=models.SET_NULL)  # who was on duty
    taken_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    invoice = models.OneToOneField("finance.Invoice", null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["department", "created_at"])]
        constraints = [
            models.CheckConstraint(
                condition=~Q(fulfilment="delivery") | ~Q(delivery_address=""),
                name="delivery_needs_address",
            ),
        ]


class OrderLine(models.Model):
    class KitchenStatus(models.TextChoices):
        NA = "na"  # not a kitchen item
        QUEUED = "queued"
        PREPARING = "preparing"
        SERVED = "served"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    qty = models.PositiveIntegerField(default=1)
    # Snapshots, so later price/plan changes don't rewrite old orders.
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_rate_pct = models.DecimalField(max_digits=5, decimal_places=2)
    kitchen_status = models.CharField(max_length=10, choices=KitchenStatus.choices, default=KitchenStatus.NA)
    note = models.CharField(max_length=200, blank=True)  # "no ice"
