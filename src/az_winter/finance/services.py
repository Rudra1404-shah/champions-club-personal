"""Money helpers every app uses. Prices are tax-exclusive; tax is added on top of the discounted net."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Invoice, InvoiceLine, Payment

CENT = Decimal("0.01")
MONEY = DecimalField(max_digits=14, decimal_places=2)


def money(x):
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def line_amounts(qty, unit_price, discount_pct=0, tax_rate_pct=0):
    """Return (net, tax) for one line."""
    net = money(Decimal(qty) * Decimal(unit_price) * (1 - Decimal(discount_pct) / 100))
    return net, money(net * Decimal(tax_rate_pct) / 100)


# Same maths in SQL, for reports over many lines.
LINE_NET = ExpressionWrapper(F("qty") * F("unit_price") * (1 - F("discount_pct") / 100), output_field=MONEY)
LINE_TAX = ExpressionWrapper(LINE_NET * F("tax_rate_pct") / 100, output_field=MONEY)


def invoice_totals(invoice):
    net = tax = Decimal(0)
    for line in invoice.lines.all():
        n, t = line_amounts(line.qty, line.unit_price, line.discount_pct, line.tax_rate_pct)
        net, tax = net + n, tax + t
    paid = sum((p.amount for p in invoice.payments.all()), Decimal(0))
    return {"subtotal": net, "tax": tax, "total": net + tax, "paid": paid, "balance": net + tax - paid}


@transaction.atomic
def bill(source, lines, *, method=None, reference="", user=None, **customer):
    """Create an invoice from line dicts; if `method` is given, record full payment now.

    lines: [{"description", "qty", "unit_price", "discount_pct", "tax_rate_pct"}]
    customer: member=, business_client= or customer_name=
    """
    invoice = Invoice.objects.create(
        number=f"TMP-{timezone.now().timestamp()}", source=source, status=Invoice.Status.ISSUED,
        issued_on=timezone.localdate(), **customer,
    )
    invoice.number = f"INV-{invoice.pk:06d}"
    invoice.save(update_fields=["number"])
    InvoiceLine.objects.bulk_create(InvoiceLine(invoice=invoice, **line) for line in lines)
    if method:
        total = invoice_totals(invoice)["total"]
        if total > 0:
            Payment.objects.create(invoice=invoice, amount=total, method=method, reference=reference,
                                   paid_at=timezone.now(), received_by=user)
        invoice.status = Invoice.Status.PAID
        invoice.save(update_fields=["status"])
    return invoice


def sum_of(qs, field):
    return qs.aggregate(v=Coalesce(Sum(field), Value(0), output_field=MONEY))["v"]
