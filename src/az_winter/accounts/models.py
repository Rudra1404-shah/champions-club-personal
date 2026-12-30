from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class ClubUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra):
        extra.setdefault("role", User.Role.OWNER)  # `createsuperuser` makes the owner, not a "member"
        return super().create_superuser(username, email, password, **extra)


class User(AbstractUser):
    """Login account for staff and for members who use the website."""

    class Role(models.TextChoices):
        OWNER = "owner"
        MANAGER = "manager"
        STAFF = "staff"
        MEMBER = "member"

    # Higher number = more power. You may only manage users, and hand out roles, below your own rank.
    RANK = {Role.MEMBER: 0, Role.STAFF: 1, Role.MANAGER: 2, Role.OWNER: 3}

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    phone = models.CharField(max_length=20, blank=True)

    objects = ClubUserManager()

    @property
    def rank(self):
        return 4 if self.is_superuser else self.RANK[self.role]
