# Champions Club — progress log

Read this first when resuming. Brief: `Sports_Club_Management_System.pdf` (court booking, shop, bar,
members, CRM, finance, HR for one club). Schema map: [docs/database.md](docs/database.md).

## Stack
Django 6.1 + Django REST Framework, PostgreSQL 18 (local, db/user `champions`), uv, package in `src/az_winter/`.
Frontend: React (Vite) planned, not started.

## How to run
```powershell
uv run python manage.py migrate
uv run python manage.py test az_winter      # all tests
uv run python manage.py runserver           # API at http://127.0.0.1:8000/api/
uv run python manage.py createsuperuser     # for /admin and API login
```

## Status
| Step | State |
|---|---|
| Database design: 7 apps, all models, migrations | ✅ done |
| PostgreSQL connected, `btree_gist` installed | ✅ done |
| Shared API setup: DRF, token auth, roles, billing helper | ✅ done |
| Members API | ✅ done, 10 tests (incl. phone normalisation) |
| Members: Postman collection + walkthrough doc | ✅ done, 22 requests all passing ([postman/](postman/), [docs/members-app.md](docs/members-app.md)) |
| Auth: login/logout, register, password change, staff management, role ranks, member self-service | ✅ done, 13 tests + full-flow test ([docs/auth.md](docs/auth.md)) |
| Auth Postman collection (`postman/auth-flow.postman_collection.json`) | ✅ 18 requests, all passing |
| Courts API (availability, booking rules, pricing) | ⏭ next |
| Sales API (shop + bar orders, stock, kitchen, checkout) | ⬜ |
| CRM API (public enquiry, trial booking, follow-ups, quotes) | ⬜ |
| Finance API (invoices, payments, expenses, owner reports) | ⬜ |
| HR API (shifts, leave approval, payslips) | ⬜ |
| React frontend | ⬜ |

Tests: 28 passing (3 courts DB-constraint, 12 members API incl. full flow, 13 accounts auth).

## API so far
| Endpoint | Who | What |
|---|---|---|
| `POST /api/auth/token/` | anyone | login → token + role (10/min throttle). Send `Authorization: Token <t>` |
| `POST /api/auth/logout/`, `change-password/` | logged in | kill token / new password + new token |
| `POST /api/auth/register/` | public | member creates website login with member_code + phone |
| `/api/auth/users/` | owner, manager | staff accounts; only roles below your own; deactivate, no delete |
| `GET /api/members/members/me/` | member | own profile + history only |
| `GET /api/auth/me/` | logged in | who am I, role, member id |
| `/api/members/plans/` | read: public, write: manager | plans and what they include |
| `/api/members/members/?search=` | staff | sign up, quick lookup by code/phone/name |
| `/api/members/members/{id}/history/` | staff | memberships, bookings, orders, invoices |
| `/api/members/memberships/?expiring_within=7` | staff | join / renew (auto end date, price, invoice) |
| `manage.py expire_memberships` | daily job | marks lapsed memberships expired |

## Decisions log (why things are the way they are)
1. **Double booking blocked by PostgreSQL** (exclusion constraint on court + time range), not just
   Python. Two desks clicking at the same moment can't both win; the DB rejects the second.
2. **Shop and bar share one Product/Order model**: "what you buy at the counter and online come
   from the same shelf". A bar tab is an Order with status `open`.
3. **Every sale becomes an Invoice; every receipt a Payment** (`finance.services.bill`). Owner
   reports are then simple sums grouped by `invoice.source` and `payment.method`.
4. **Prices are copied (snapshotted)** onto bookings, order lines and memberships so later price
   changes don't rewrite old records.
5. **Roles on the User model** (owner / manager / staff / member) checked by 4 small permission
   classes in `permissions.py`. Default for every endpoint is staff-only; public endpoints opt out.
6. **Membership renewals add rows** instead of editing, so history is kept. Only one `active` per
   member (DB partial unique constraint). DRF's auto-copy of that rule is disabled in
   `MembershipSerializer` because `create()` expires the old row first (found by a failing test).
7. **Phones are normalised before saving** (`members/serializers.py → normalize_phone`): one stored
   format (`+919876543210`), so `unique=True` really blocks duplicates. Default country `+91`.
   Lead, BusinessClient and booking guest phones are not normalised yet; reuse `normalize_phone` there.
8. **Role ladder** member < staff < manager < owner (superuser above all): you can only manage users and
   give roles below your own rank. `createsuperuser` makes an owner.
9. **Booleans that default to True need `extra_kwargs = {"field": {"default": True}}`** in their serializer:
   form posts omit unticked checkboxes and DRF reads that as False (bug caught by the flow test on
   `User.is_active` and `Plan.is_active`). Apply this to Product/Court serializers next.

## Interview notes: what each piece does
- `settings.py → REST_FRAMEWORK`: token + session login, staff-only by default, filtering/search,
  pagination of 50.
- `permissions.py`: `IsStaff`, `IsManager`, `PublicReadStaffWrite`, `PublicReadManagerWrite`.
  "Public read" is what lets the future website show plans/products without a login.
- `finance/services.py`: `line_amounts` (discount then tax, rounded to paise), `bill()` creates
  invoice + lines (+ payment if paid now) in one DB transaction, so money never half-saves.
- `members/serializers.py`: validation lives here: junior age limit, inactive plan, default end
  date = start + plan duration, default price = plan price. `create()` = renewal + billing.
- `members/views.py`: ViewSets = full CRUD in a few lines; `@action history` = one extra endpoint;
  `expiring_within` = renewal reminder list.
- `members/models.py → Member.active_membership()`: checks status *and* dates, so it's right
  even if the nightly expiry job hasn't run.

## Testing in Postman
Collection: `postman/Champions Club - Members/` (Postman converted the original JSON into this folder of YAML files when it was imported). Open it in Postman, set `username`/`password` in the collection's
Variables tab (a user from `createsuperuser`), then run it top to bottom. Each request has pass/fail tests.
Each app will get its own collection in `postman/`.

**Gotcha:** Postman sends a variable's *current value* (held in the app), not the value saved in the YAML file. After changing a file value, hover the `{{var}}` in a request and edit it there, or restart Postman. Keep `password` as `""` in the file so the real password is never committed.

## Next session: start here
Auth is done (see docs/auth.md). Build the Courts API: free-slot grid per date, booking create with max 2/day per member,
price = court walk-in rate minus plan court discount, cancel, social-play join, turn the DB
"slot taken" error into a clean 400.
