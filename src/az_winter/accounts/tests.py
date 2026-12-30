from datetime import date

from django.core.cache import cache
from rest_framework.test import APITestCase

from az_winter.members.models import Member

from .models import User

PW = "Club-pass-2027!"  # test-only password that passes Django's validators


class AuthTest(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in the cache; start each test fresh
        self.owner = User.objects.create_superuser("owner", password=PW)
        self.manager = User.objects.create_user("manager", password=PW, role="manager")
        self.staff = User.objects.create_user("desk", password=PW, role="staff")

    def login(self, username, password=PW):
        return self.client.post("/api/auth/token/", {"username": username, "password": password})

    def use(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

    # --- authentication -------------------------------------------------
    def test_superuser_is_owner(self):
        self.assertEqual(self.owner.role, "owner")

    def test_login_returns_token_and_role(self):
        r = self.login("desk")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["role"], "staff")
        self.assertTrue(r.data["token"])
        self.assertEqual(self.login("desk", "wrong").status_code, 400)

    def test_login_is_throttled(self):
        codes = [self.login("desk", "wrong").status_code for _ in range(11)]
        self.assertEqual(codes[-1], 429)  # 10/minute, then "Too Many Requests"

    def test_logout_kills_token(self):
        self.use(self.login("desk").data["token"])
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_change_password_rotates_token(self):
        old = self.login("desk").data["token"]
        self.use(old)
        self.assertEqual(self.client.post("/api/auth/change-password/",
                                          {"old_password": "nope", "new_password": "x"}).status_code, 400)
        r = self.client.post("/api/auth/change-password/", {"old_password": PW, "new_password": "New-club-pass-9"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)  # old token dead
        self.use(r.data["token"])
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        self.assertEqual(self.login("desk", "New-club-pass-9").status_code, 200)

    def test_deactivated_user_is_locked_out(self):
        token = self.login("desk").data["token"]
        self.staff.is_active = False
        self.staff.save()
        self.use(token)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    # --- authorization: who may manage whom -----------------------------
    def new_user(self, role, username="newbie"):
        return self.client.post("/api/auth/users/", {"username": username, "password": PW, "role": role})

    def test_staff_cannot_manage_users(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get("/api/auth/users/").status_code, 403)

    def test_manager_creates_staff_but_not_managers(self):
        self.client.force_authenticate(self.manager)
        self.assertEqual(self.new_user("staff").status_code, 201)
        self.assertEqual(self.new_user("manager", "m2").status_code, 400)
        self.assertEqual(self.new_user("owner", "o2").status_code, 400)

    def test_owner_creates_manager(self):
        self.client.force_authenticate(self.owner)
        r = self.new_user("manager")
        self.assertEqual(r.status_code, 201)
        self.assertNotIn("password", r.data)  # never sent back
        newbie = User.objects.get(username="newbie")
        self.assertTrue(newbie.check_password(PW))  # stored hashed
        self.assertTrue(newbie.is_active)  # form posts must not create locked accounts

    def test_weak_password_rejected(self):
        self.client.force_authenticate(self.owner)
        r = self.client.post("/api/auth/users/", {"username": "weak", "password": "12345678", "role": "staff"})
        self.assertEqual(r.status_code, 400)

    def test_manager_cannot_edit_owner_or_self(self):
        self.client.force_authenticate(self.manager)
        self.assertEqual(self.client.patch(f"/api/auth/users/{self.owner.id}/", {"first_name": "x"}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/auth/users/{self.manager.id}/", {"role": "owner"}).status_code, 400)
        self.assertEqual(self.client.patch(f"/api/auth/users/{self.manager.id}/", {"first_name": "x"}).status_code, 403)

    def test_manager_deactivates_staff_no_delete(self):
        self.client.force_authenticate(self.manager)
        r = self.client.patch(f"/api/auth/users/{self.staff.id}/", {"is_active": False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.delete(f"/api/auth/users/{self.staff.id}/").status_code, 405)

    # --- member self-registration ---------------------------------------
    def test_register_links_member_and_hides_which_part_was_wrong(self):
        Member.objects.create(member_code="M9", first_name="Asha", last_name="Rao", phone="+919876543210",
                              date_of_birth=date(1995, 1, 1))
        body = {"member_code": "M9", "phone": "98765 43210", "username": "asha", "password": PW}
        wrong_phone = self.client.post("/api/auth/register/", {**body, "phone": "9999999999"})
        wrong_code = self.client.post("/api/auth/register/", {**body, "member_code": "NOPE"})
        self.assertEqual(wrong_phone.status_code, 400)
        self.assertEqual(wrong_phone.data, wrong_code.data)  # same message: no probing
        r = self.client.post("/api/auth/register/", body)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["role"], "member")
        self.assertEqual(Member.objects.get().user.username, "asha")
        again = self.client.post("/api/auth/register/", {**body, "username": "asha2"})
        self.assertEqual(again.status_code, 400)  # one login per member
