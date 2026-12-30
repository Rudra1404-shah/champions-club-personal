# Authentication and authorization

**Authentication** = *who are you?* (login, token). **Authorization** = *what may you do?* (roles, permissions).
Code: `src/az_winter/accounts/` and `src/az_winter/permissions.py`.

## How a logged-in request works
```
POST /api/auth/token/ {username, password}  →  {"token": "9f3c...", "role": "staff", ...}
GET  /api/members/members/   header  Authorization: Token 9f3c...
      │
      ├─ TokenAuthentication: looks the token up → request.user (inactive user → 401)
      ├─ permission class:    IsStaff / IsManager / IsMemberUser / PublicRead...  → 403 if not allowed
      └─ view runs
```
The token is a random key stored in the `authtoken_token` table: one per user. Delete the row and the
user is logged out everywhere, which is what logout, password change and deactivation rely on.

## Endpoints (`/api/auth/`)
| Endpoint | Who | What and why |
|---|---|---|
| `POST token/` | anyone | Login. Returns the token **and** role/member id, so the frontend picks the right screens. Throttled to 10/minute (stops password guessing; 11th try → 429). |
| `POST logout/` | logged in | Deletes the token, so it stops working at once (204). |
| `GET me/` | logged in | Who am I. |
| `POST change-password/` | logged in | Needs the old password; Django's password rules apply; returns a **new** token (a stolen old token dies). |
| `POST register/` | public | A member who joined at the desk creates a website login by proving `member_code` + `phone`. Throttled 20/hour. |
| `users/` | owner, manager | Staff account management: list, create, edit, deactivate (`PATCH {"is_active": false}`). No delete. |
| `GET /api/members/members/me/` | members | Own profile + history only. |

## The role ladder (authorization)
`member (0) < staff (1) < manager (2) < owner (3)`; a superuser counts as 4. Stored as `User.role`;
`User.rank` turns it into a number. **One rule covers everything: you can only manage users, and hand out
roles, below your own rank.**
- Manager creates staff ✅, a manager or owner ❌ (`validate_role` → 400).
- Manager edits the owner ❌ (403). Nobody edits their own account through `users/` (403): no self-promotion,
  no password change without the old password; use `change-password/`.
- `createsuperuser` makes an **owner** (`ClubUserManager`), not a member.

Which endpoint needs which role (`permissions.py`):
| Class | Allows | Used for |
|---|---|---|
| `IsStaff` (default everywhere) | staff, manager, owner | front desk work |
| `IsManager` | manager, owner | user management, money, approvals |
| `PublicReadManagerWrite` | anyone reads, managers write | plans and prices |
| `PublicReadStaffWrite` | anyone reads, staff write | (courts, products, coming next) |
| `IsMemberUser` | users linked to a Member | `members/me/` |

*Why staff-only by default?* An endpoint someone forgets to protect stays locked; public endpoints must opt out.

## Security decisions worth saying in an interview
- **Passwords are hashed** (`create_user` / `set_password`), never stored or returned in plain text
  (`password` is `write_only`).
- **Django's password validators** run on every new password: too short, too common, all digits, too
  like the username.
- **Register gives one vague error** for wrong code, wrong phone or "already registered", so attackers
  can't tell which member codes exist. Plus throttling.
- **Deactivate, don't delete**: history (who sold what) stays; `TokenAuthentication` rejects inactive users at once.
- **Bug found by the flow test**: in *form* posts a missing checkbox means `False` to DRF, so new users and plans
  were created inactive. Fixed with `extra_kwargs = {"is_active": {"default": True}}`. Rule for every
  serializer: booleans that default to `True` need this.

## Known limits
- Tokens don't expire on their own (DRF's simple token). Fine for staff devices; upgrade to JWT with expiry
  (`djangorestframework-simplejwt`) when the public React site launches.
- There's no "forgot password" email yet; staff reset it via `users/` or the admin panel.
- Throttling uses the in-memory cache, so the limit is per server process. Use Redis if you run several.

## Tests
`accounts/tests.py` (13 tests) + `members/tests.py → FullMembershipFlowTest` (owner → desk → member → logout
→ deactivate, all with real tokens). Postman: `postman/auth-flow.postman_collection.json` (18 requests).
