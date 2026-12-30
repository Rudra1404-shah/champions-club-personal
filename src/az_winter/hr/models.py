from django.conf import settings
from django.db import models
from django.db.models import Q


class Employee(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="employee")
    job_title = models.CharField(max_length=60)  # front desk, bartender, coach, chef...
    monthly_salary = models.DecimalField(max_digits=10, decimal_places=2)
    annual_leave_days = models.PositiveSmallIntegerField(default=18)
    hired_on = models.DateField()
    left_on = models.DateField(null=True, blank=True)

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class Shift(models.Model):
    class Area(models.TextChoices):
        FRONT_DESK = "front_desk"
        BAR = "bar"
        KITCHEN = "kitchen"
        SHOP = "shop"
        COURTS = "courts"

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="shifts")
    area = models.CharField(max_length=12, choices=Area.choices)
    start = models.DateTimeField()
    end = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["start"])]
        constraints = [models.CheckConstraint(condition=Q(end__gt=models.F("start")), name="shift_end_after_start")]


class LeaveRequest(models.Model):
    class Kind(models.TextChoices):
        ANNUAL = "annual"
        SICK = "sick"
        UNPAID = "unpaid"

    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_requests")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(end_date__gte=models.F("start_date")), name="leave_end_not_before_start")]


class Payslip(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="payslips")
    period = models.DateField()  # first day of the month
    gross = models.DecimalField(max_digits=10, decimal_places=2)
    deductions = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    net = models.DecimalField(max_digits=10, decimal_places=2)
    expense = models.OneToOneField("finance.Expense", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee", "period"], name="one_payslip_per_month")]
