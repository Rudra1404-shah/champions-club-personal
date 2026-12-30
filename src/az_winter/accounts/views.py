from rest_framework import mixins, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from az_winter.permissions import IsManager

from .models import User
from .serializers import ChangePasswordSerializer, RegisterSerializer, UserSerializer


def _user_info(user):
    member = getattr(user, "member", None)
    return {"id": user.id, "username": user.username, "name": user.get_full_name(), "role": user.role,
            "is_superuser": user.is_superuser, "member_id": member.id if member else None}


class LoginView(ObtainAuthToken):
    """POST username + password -> token plus who you are, so the frontend knows which screens to show."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"  # slows down password guessing

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, **_user_info(user)})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request):
    Token.objects.filter(user=request.user).delete()  # token stops working immediately
    return Response(status=204)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    return Response(_user_info(request.user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_password(request):
    s = ChangePasswordSerializer(data=request.data, context={"request": request})
    s.is_valid(raise_exception=True)
    request.user.set_password(s.validated_data["new_password"])
    request.user.save(update_fields=["password"])
    # New password = new token: anyone holding the old token is logged out.
    Token.objects.filter(user=request.user).delete()
    return Response({"token": Token.objects.create(user=request.user).key})


class RegisterView(APIView):
    """Public: a member who joined at the desk creates their website login."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_form"  # 20/hour per IP: stops guessing member codes

    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        return Response({"token": Token.objects.create(user=user).key, **_user_info(user)}, status=201)


class UserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                  mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Owner/manager manage accounts. No delete: deactivate with PATCH {"is_active": false} to keep history."""

    serializer_class = UserSerializer
    permission_classes = [IsManager]
    filterset_fields = ["role", "is_active"]
    search_fields = ["username", "first_name", "last_name", "email"]

    def get_queryset(self):
        return User.objects.order_by("username")

    def perform_update(self, serializer):
        target, actor = serializer.instance, self.request.user
        if target == actor:  # stops self-promotion and password change without the old password
            raise PermissionDenied("Use /api/auth/change-password/ for your own account.")
        if target.rank >= actor.rank:
            raise PermissionDenied("You can only edit users below your own role.")
        serializer.save()
