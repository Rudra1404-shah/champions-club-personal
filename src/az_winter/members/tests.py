from datetime import date, timedelta

from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase

from az_winter.accounts.models import User

from .models import Member, Membership, Plan


class MembersApiTest(APITestCase):
    def setUp(self):
        self.desk = User.objects.create_user("desk", password="x", role="staff")
        self.client.force_authenticate(self.desk)
        self.gold = Plan.objects.create(name="Gold", tier="gold", price=20000, court_discount_pct=100)
        self.junior = Plan.objects.create(name="Junior", tier="junior", price=5000, max_age=17)
        self.today = timezone.localdate()
        self.adult = Member.objects.create(member_code="M001", first_name="Asha", last_name="Rao",
                                           phone="900", date_of_birth=date(1990, 5, 1))

    def join(self, plan, member=None, **extra):
        return self.client.post("/api/members/memberships/", {
            "member": (member or self.adult).id, "plan": plan.id, "start_date": self.today, **extra})

    def test_public_sees_plans_but_cannot_edit(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/members/plans/").status_code, 200)
        self.assertEqual(self.client.post("/api/members/plans/", {}).status_code, 401)

    def test_staff_cannot_change_prices(self):
        r = self.client.patch(f"/api/members/plans/{self.gold.id}/", {"price": 1})
        self.assertEqual(r.status_code, 403)

    def test_join_fills_defaults_and_bills(self):
        r = self.join(self.gold, payment_method="upi")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["end_date"], str(self.today + timedelta(days=365)))
        m = Membership.objects.get()
        self.assertEqual(m.invoice.status, "paid")
        self.assertEqual(m.invoice.payments.get().amount, 20000)

    def test_junior_plan_rejects_adults(self):
        r = self.join(self.junior)
        self.assertEqual(r.status_code, 400)
        self.assertIn("plan", r.data)

    def test_renewal_keeps_one_active_and_history(self):
        self.join(self.gold)
        self.assertEqual(self.join(self.gold).status_code, 201)
        self.assertEqual(Membership.objects.filter(status="active").count(), 1)
        self.assertEqual(Membership.objects.count(), 2)

    def test_quick_search_and_active_plan_shown(self):
        self.join(self.gold)
        r = self.client.get("/api/members/members/?search=900")
        self.assertEqual(r.data["results"][0]["active_membership"]["plan"], "Gold")

    def test_expiring_soon_and_expiry_job(self):
        Membership.objects.create(member=self.adult, plan=self.gold, price_paid=0,
                                  start_date=self.today - timedelta(days=360), end_date=self.today + timedelta(days=3))
        self.assertEqual(self.client.get("/api/members/memberships/?expiring_within=7").data["count"], 1)
        Membership.objects.update(end_date=self.today - timedelta(days=1))
        call_command("expire_memberships", stdout=open("nul" if __import__("os").name == "nt" else "/dev/null", "w"))
        self.assertEqual(Membership.objects.get().status, "expired")


class PhoneNormalizationTest(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user("desk", password="x", role="staff"))

    def test_normalize_phone(self):
        from rest_framework.exceptions import ValidationError

        from .serializers import normalize_phone
        for raw in ["9876543210", "98765 43210", "098765-43210", "+91 98765 43210", "0091 9876543210",
                    "919876543210", "(+91) 98765.43210"]:
            self.assertEqual(normalize_phone(raw), "+919876543210", raw)
        self.assertEqual(normalize_phone("+44 20 7946 0958"), "+442079460958")  # foreign numbers kept
        for bad in ["12345", "98765abc10", "+91 98765 43210 99999", ""]:
            with self.assertRaises(ValidationError, msg=bad):
                normalize_phone(bad)

    def signup(self, phone, code):
        return self.client.post("/api/members/members/", {
            "member_code": code, "first_name": "A", "last_name": "B", "phone": phone, "date_of_birth": "1990-01-01"})

    def test_api_stores_normalized_and_blocks_disguised_duplicates(self):
        r = self.signup("98765 43210", "P1")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["phone"], "+919876543210")
        r = self.signup("+91-98765-43210", "P2")  # same number, different spelling
        self.assertEqual(r.status_code, 400)
        self.assertIn("already exists", str(r.data["phone"]))
        self.assertEqual(self.signup("12ab", "P3").status_code, 400)

    def test_editing_member_keeps_own_phone(self):
        member_id = self.signup("9876543210", "P1").data["id"]
        r = self.client.patch(f"/api/members/members/{member_id}/", {"phone": "+91 98765 43210", "notes": "hi"})
        self.assertEqual(r.status_code, 200, r.data)


class FullMembershipFlowTest(APITestCase):
    """The whole story with real logins: owner -> staff -> member, each using their own token."""

    PW = "Club-pass-2027!"

    def as_token(self, token=None):
        self.client.credentials(**({"HTTP_AUTHORIZATION": f"Token {token}"} if token else {}))

    def login(self, username, password=None):
        self.as_token()
        r = self.client.post("/api/auth/token/", {"username": username, "password": password or self.PW})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["token"]

    def test_full_flow(self):
        from django.core.cache import cache
        cache.clear()
        User.objects.create_superuser("owner", password=self.PW)

        # 1. Owner logs in, creates a front-desk account and the Gold plan.
        self.as_token(self.login("owner"))
        self.assertEqual(self.client.post("/api/auth/users/", {"username": "desk", "password": self.PW,
                                                               "role": "staff"}).status_code, 201)
        gold = self.client.post("/api/members/plans/", {"name": "Gold", "tier": "gold", "price": "20000",
                                                        "court_discount_pct": "100"}).data["id"]

        # 2. Desk logs in, can't change prices, signs up a member and sells Gold.
        self.as_token(self.login("desk"))
        self.assertEqual(self.client.patch(f"/api/members/plans/{gold}/", {"price": "1"}).status_code, 403)
        m = self.client.post("/api/members/members/", {"member_code": "M100", "first_name": "Asha", "last_name": "Rao",
                                                       "phone": "98765 43210", "date_of_birth": "1995-04-12"}).data
        r = self.client.post("/api/members/memberships/", {"member": m["id"], "plan": gold,
                                                           "start_date": str(timezone.localdate()), "payment_method": "upi"})
        self.assertEqual(r.status_code, 201, r.data)

        # 3. Member creates their own login at home (phone typed differently) and sees only their own data.
        self.as_token()
        r = self.client.post("/api/auth/register/", {"member_code": "M100", "phone": "+91-98765-43210",
                                                     "username": "asha", "password": self.PW})
        self.assertEqual(r.status_code, 201, r.data)
        self.as_token(r.data["token"])
        me = self.client.get("/api/members/members/me/").data
        self.assertEqual(me["profile"]["active_membership"]["tier"], "gold")
        self.assertEqual(len(me["invoices"]), 1)
        self.assertEqual(self.client.get("/api/members/members/").status_code, 403)  # not other members
        self.assertEqual(self.client.get(f"/api/members/members/{m['id']}/history/").status_code, 403)

        # 4. Member logs out: token is dead.
        self.client.post("/api/auth/logout/")
        self.assertEqual(self.client.get("/api/members/members/me/").status_code, 401)

        # 5. Owner deactivates the desk account: desk is locked out at once.
        desk_token = self.login("desk")
        self.as_token(self.login("owner"))
        desk_id = self.client.get("/api/auth/users/?search=desk").data["results"][0]["id"]
        self.client.patch(f"/api/auth/users/{desk_id}/", {"is_active": False})
        self.as_token(desk_token)
        self.assertEqual(self.client.get("/api/members/members/").status_code, 401)

    def test_staff_has_no_member_self_service(self):
        self.client.force_authenticate(User.objects.create_user("desk", password="x", role="staff"))
        self.assertEqual(self.client.get("/api/members/members/me/").status_code, 403)
