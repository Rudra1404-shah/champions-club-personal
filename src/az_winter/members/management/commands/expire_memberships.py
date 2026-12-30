from django.core.management.base import BaseCommand
from django.utils import timezone

from az_winter.members.models import Membership


class Command(BaseCommand):
    help = "Mark memberships past their end date as expired. Schedule daily (Task Scheduler / cron)."

    def handle(self, *args, **opts):
        n = Membership.objects.filter(status=Membership.Status.ACTIVE, end_date__lt=timezone.localdate()).update(
            status=Membership.Status.EXPIRED)
        self.stdout.write(f"Expired {n} memberships")
