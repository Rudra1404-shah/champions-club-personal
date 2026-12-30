from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers

from az_winter.members.models import Member
from az_winter.members.serializers import normalize_phone

from .models import User


class UserSerializer(serializers.ModelSerializer):
    """Owner/manager managing staff accounts."""

    password = serializers.CharField(write_only=True, required=False, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "phone", "role", "is_active",
                  "password", "last_login", "date_joined"]
        read_only_fields = ["last_login", "date_joined"]
        # A missing checkbox in form data means False to DRF; without this, users made from forms start inactive.
        extra_kwargs = {"is_active": {"default": True}}

    def validate_role(self, role):
        actor = self.context["request"].user
        if User.RANK[role] >= actor.rank:
            raise serializers.ValidationError("You can only give roles below your own.")
        return role

    def validate(self, data):
        if not self.instance and not data.get("password"):
            raise serializers.ValidationError({"password": "Required for a new user."})
        if data.get("password"):
            # Django's password rules (length, too common, all digits, too like the username)
            validate_password(data["password"], User(username=data.get("username", "")))
        return data

    def create(self, data):
        return User.objects.create_user(**data)

    def update(self, user, data):
        password = data.pop("password", None)
        if password:
            user.set_password(password)
        return super().update(user, data)


class RegisterSerializer(serializers.Serializer):
    """A member who joined at the desk creates their own website login.

    They prove who they are with two things the desk gave/knows: member code and phone.
    """

    member_code = serializers.CharField()
    phone = serializers.CharField()
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    NOT_FOUND = "No member matches that code and phone, or they already have an account."

    def validate(self, data):
        try:
            phone = normalize_phone(data["phone"])
        except serializers.ValidationError:
            raise serializers.ValidationError(self.NOT_FOUND)
        # Same message whether the code, the phone or the "already registered" check fails,
        # so nobody can probe which member codes exist.
        member = Member.objects.filter(member_code=data["member_code"], phone=phone, user__isnull=True).first()
        if not member:
            raise serializers.ValidationError(self.NOT_FOUND)
        if User.objects.filter(username__iexact=data["username"]).exists():
            raise serializers.ValidationError({"username": "That username is taken."})
        validate_password(data["password"], User(username=data["username"], first_name=member.first_name))
        data["member"] = member
        return data

    @transaction.atomic
    def create(self, data):
        member = data["member"]
        user = User.objects.create_user(
            username=data["username"], password=data["password"], role=User.Role.MEMBER,
            first_name=member.first_name, last_name=member.last_name, email=member.email, phone=member.phone,
        )
        member.user = user
        member.save(update_fields=["user"])
        return user


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate(self, data):
        user = self.context["request"].user
        if not user.check_password(data["old_password"]):
            raise serializers.ValidationError({"old_password": "Wrong password."})
        validate_password(data["new_password"], user)
        return data
