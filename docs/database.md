# Database design — Champions Club

PostgreSQL, modelled as Django apps. Code lives in the uv package `src/az_winter/` (Django settings + one sub-package per app); source of truth is each app's `models.py`; this page is the map.

## Apps and what each solves

| App | Tables | Scene from the brief |
|---|---|---|
| `accounts` | User (role: owner / manager / staff / member) | logins for staff and online members |
| `members` | Plan, Member, Membership | new member, plan entitlements, expiry, quick lookup (`member_code`, `phone`) |
| `courts` | Sport, Court, Booking, BookingParticipant | 1-hour sessions on :00/:30, member vs walk-in price, Friday social play, trials |
| `sales` | Category, Product, BarTable, Order, OrderLine | shop + bar on one shelf, low stock, online pickup/delivery, bar tabs, kitchen queue |
| `crm` | Lead, LeadNote, Quote | website enquiry → follow-up → quote → member |
| `finance` | BusinessClient, Invoice, InvoiceLine, Payment, Expense | all income in one place, by source and method; what is owed; tax |
| `hr` | Employee, Shift, LeaveRequest, Payslip | shifts, leave approval, payroll |

## ER diagram

```mermaid
erDiagram
    User ||--o| Member : "optional login"
    User ||--o| Employee : is
    Plan ||--o{ Membership : "sold as"
    Member ||--o{ Membership : has
    Sport ||--o{ Court : has
    Court ||--o{ Booking : "booked in"
    Member ||--o{ Booking : makes
    Booking ||--o{ BookingParticipant : "social players"
    Lead ||--o{ Booking : "trial"
    Category ||--o{ Product : groups
    Product ||--o{ OrderLine : "sold in"
    Order ||--o{ OrderLine : contains
    Member ||--o{ Order : places
    BarTable ||--o{ Order : "seated at"
    Shift ||--o{ Order : "taken during"
    Lead ||--o{ LeadNote : "follow-ups"
    Lead ||--o{ Quote : receives
    Lead |o--o| Member : "converts to"
    Invoice ||--o{ InvoiceLine : contains
    Invoice ||--o{ Payment : "paid by"
    Member ||--o{ Invoice : billed
    BusinessClient ||--o{ Invoice : billed
    Booking }o--o| Invoice : billed
    Order |o--o| Invoice : billed
    Membership }o--o| Invoice : billed
    Employee ||--o{ Shift : works
    Employee ||--o{ LeaveRequest : requests
    Employee ||--o{ Payslip : paid
    Payslip |o--o| Expense : "posted as"
```

## Key decisions

- **No double booking is enforced by Postgres**, not app code: an exclusion constraint
  (`court =`, `tstzrange(start,end) &&`, only `status='confirmed'`) needs the `btree_gist`
  extension, created in `src/az_winter/courts/migrations/0001_initial.py`. Social play is *one* booking with
  many `BookingParticipant` rows, so it obeys the same rule.
- **Max 2 bookings per member per day** can't be a DB constraint; enforce it in the booking
  service (indexed by `member, start`).
- **Shop and bar share `Product`/`Order`** (`department` field). Counter and online orders decrement
  the same `stock_qty`; `track_stock=False` for cooked food. Low stock = `stock_qty <= low_stock_threshold`.
- **A bar tab is an `Order` with status `open`**, closed and invoiced when the guest settles.
- **Prices are snapshotted** on `Booking.price`, `OrderLine.unit_price/discount_pct/tax_rate_pct`,
  `Membership.price_paid`, so plan or price changes never rewrite history.
- **Membership history**: a renewal or plan change is a new `Membership` row; only one may be
  `active` per member (partial unique constraint). Expiry jobs query `end_date`.
- **Finance**: every sale ends as an `Invoice` (`source` = membership/court/shop/bar/business);
  money in = `Payment` (cash/card/UPI/online); money out = `Expense` (payroll links from `Payslip`).
  "How much did we earn, from where, what do we owe" is then three aggregate queries.
