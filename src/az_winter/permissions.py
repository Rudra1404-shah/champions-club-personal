from rest_framework.permissions import SAFE_METHODS, BasePermission

STAFF_ROLES = {"owner", "manager", "staff"}
MANAGER_ROLES = {"owner", "manager"}


def _has_role(user, roles):
    return bool(user and user.is_authenticated and (user.is_superuser or user.role in roles))


class IsStaff(BasePermission):
    """Default for every endpoint: front desk, bar and shop staff and above."""

    def has_permission(self, request, view):
        return _has_role(request.user, STAFF_ROLES)


class IsManager(BasePermission):
    """Money, payroll, approvals: owner and managers only."""

    def has_permission(self, request, view):
        return _has_role(request.user, MANAGER_ROLES)


class PublicReadStaffWrite(BasePermission):
    """Website can read (plans, products, courts); only staff can change."""

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or _has_role(request.user, STAFF_ROLES)


class PublicReadManagerWrite(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or _has_role(request.user, MANAGER_ROLES)


class IsMemberUser(BasePermission):
    """A logged-in user linked to a Member row: may see only their own data."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user, "member"))
