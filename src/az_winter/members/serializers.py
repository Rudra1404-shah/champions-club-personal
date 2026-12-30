import re
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from az_winter.finance.models import Payment
from az_winter.finance.services import bill

from .models import Member, Membership, Plan

DEFAULT_COUNTRY_CODE = "+91"  # the club is in India; numbers typed without a country code are Indian


def normalize_phone(raw):
    """Store every phone one way (+<country><number>) so duplicates and searches line up.

    "98765 43210", "098765-43210", "+91 98765 43210", "0091 9876543210" -> "+919876543210"
    """
    phone = re.sub(r"[\s\-().]", "", raw)
    if phone.startswith("00"):  # international dialling prefix
        phone = "+" + phone[2:]
    if not phone.startswith("+"):
        phone = phone.lstrip("0")  # trunk prefix: 098765... -> 98765...
        phone = DEFAULT_COUNTRY_CODE + phone if len(phone) == 10 else "+" + phone
    if not re.fullmatch(r"\+\d{10,15}", phone):
        raise serializers.ValidationError("Enter a valid phone number, e.g. 98765 43210 or +91 98765 43210.")
    return phone


class PlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = "__all__"
        # Form posts omit unticked checkboxes and DRF reads that as False: keep new plans on sale by default.
        extra_kwargs = {"is_active": {"default": True}}


class MembershipSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True)
    # Write-only: if the desk takes payment now, we create a paid invoice in the same step.
    payment_method = serializers.ChoiceField(choices=Payment.Method.choices, write_only=True, required=False)

    class Meta:
        model = Membership
        fields = ["id", "member", "plan", "plan_name", "start_date", "end_date", "status",
                  "price_paid", "invoice", "payment_method"]
        read_only_fields = ["status", "invoice"]
        extra_kwargs = {"end_date": {"required": False}, "price_paid": {"required": False}}
        # DRF would copy the DB's "one active membership" rule and reject renewals up front;
        # create() expires the old one first instead, and Postgres still guards the rule.
        validators = []

    def validate(self, data):
        plan, member = data["plan"], data["member"]
        if not plan.is_active:
            raise serializers.ValidationError({"plan": "This plan is no longer sold."})
        if plan.max_age is not None and member.age_on(data["start_date"]) > plan.max_age:
            raise serializers.ValidationError({"plan": f"{plan.name} is only for members aged {plan.max_age} or under."})
        # Defaults come from the plan so the desk only picks member + plan + start date.
        data.setdefault("end_date", data["start_date"] + timedelta(days=plan.duration_days))
        data.setdefault("price_paid", plan.price)
        return data

    @transaction.atomic
    def create(self, data):
        method = data.pop("payment_method", None)
        # Renewal or plan change: close the old period so only one is ever active (DB enforces this too).
        Membership.objects.filter(member=data["member"], status=Membership.Status.ACTIVE).update(
            status=Membership.Status.EXPIRED)
        data["invoice"] = bill(
            "membership",
            [{"description": f"{data['plan'].name} membership", "qty": 1, "unit_price": data["price_paid"]}],
            method=method, member=data["member"], user=self.context["request"].user,
        )
        return super().create(data)


class MemberSerializer(serializers.ModelSerializer):
    active_membership = serializers.SerializerMethodField()

    class Meta:
        model = Member
        fields = ["id", "member_code", "first_name", "last_name", "phone", "email", "date_of_birth",
                  "photo", "joined_on", "notes", "user", "active_membership"]
        # DRF's automatic unique check would compare the raw text ("98765 43210") before we
        # normalise it; validate_phone does the uniqueness check on the normalised value instead.
        extra_kwargs = {"phone": {"validators": []}}

    def validate_phone(self, value):
        phone = normalize_phone(value)
        others = Member.objects.filter(phone=phone)
        if self.instance:  # editing: the member's own number is not a duplicate
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError("A member with this phone number already exists.")
        return phone

    def get_active_membership(self, member):
        m = member.active_membership()
        if not m:
            return None
        return {"id": m.id, "plan": m.plan.name, "tier": m.plan.tier, "end_date": m.end_date,
                "days_left": (m.end_date - timezone.localdate()).days}
