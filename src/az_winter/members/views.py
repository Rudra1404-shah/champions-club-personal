from datetime import timedelta

from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from az_winter.permissions import IsMemberUser, PublicReadManagerWrite

from .models import Member, Membership, Plan
from .serializers import MemberSerializer, MembershipSerializer, PlanSerializer


class PlanViewSet(viewsets.ModelViewSet):
    """Anyone (the public website) can see plans and prices; only managers change them."""

    serializer_class = PlanSerializer
    permission_classes = [PublicReadManagerWrite]

    def get_queryset(self):
        qs = Plan.objects.order_by("price")
        return qs if self.request.user.is_authenticated else qs.filter(is_active=True)


class MemberViewSet(viewsets.ModelViewSet):
    """Front desk: sign up, find quickly (?search=code/phone/name), see history."""

    queryset = Member.objects.order_by("last_name", "first_name")
    serializer_class = MemberSerializer
    search_fields = ["member_code", "phone", "first_name", "last_name", "email"]

    @action(detail=True)
    def history(self, request, pk=None):
        return Response(self._history(self.get_object()))

    @action(detail=False, permission_classes=[IsMemberUser])
    def me(self, request):
        """Member self-service: GET /api/members/members/me/ -> own profile + history, nobody else's."""
        member = request.user.member
        return Response({"profile": MemberSerializer(member).data, **self._history(member)})

    @staticmethod
    def _history(member):
        return {
            "memberships": MembershipSerializer(member.memberships.select_related("plan").order_by("-start_date"),
                                                many=True).data,
            "bookings": list(member.bookings.order_by("-start")[:20].values("id", "court__name", "start", "status", "price")),
            "orders": list(member.orders.order_by("-created_at")[:20].values("id", "department", "status", "created_at")),
            "invoices": list(member.invoices.order_by("-issued_on")[:20].values("id", "number", "source", "status", "issued_on")),
        }


class MembershipViewSet(viewsets.ModelViewSet):
    """?expiring_within=7 lists memberships ending in the next 7 days, for renewal calls."""

    serializer_class = MembershipSerializer
    filterset_fields = ["member", "plan", "status"]
    http_method_names = ["get", "post", "patch"]  # history is never deleted; cancel by PATCH status

    def get_queryset(self):
        qs = Membership.objects.select_related("plan").order_by("end_date")
        days = self.request.query_params.get("expiring_within")
        if days and days.isdigit():
            today = timezone.localdate()
            qs = qs.filter(status=Membership.Status.ACTIVE, end_date__range=(today, today + timedelta(days=int(days))))
        return qs
