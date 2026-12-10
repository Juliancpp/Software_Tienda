from decimal import Decimal
from django.conf import settings
from django.db import models


class CashRegisterSession(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Abierta"
        CLOSED = "closed", "Cerrada"

    store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="cash_sessions"
    )
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="opened_cash_sessions",
    )
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="closed_cash_sessions",
    )
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.OPEN
    )
    opening_amount = models.DecimalField(
        "Monto inicial (USD)", max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    expected_cash = models.DecimalField(
        "Efectivo esperado (USD)",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    counted_cash = models.DecimalField(
        "Efectivo contado (USD)",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    difference = models.DecimalField(
        "Diferencia (USD)",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    opening_notes = models.TextField(blank=True, default="")
    closing_notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-opened_at"]
        verbose_name = "Sesión de caja"
        verbose_name_plural = "Sesiones de caja"

    def compute_summary(self) -> dict[str, Decimal | int]:
        from sales.models import Sale, SalePayment, SaleReturn

        completed_sales = self.sales.filter(status=Sale.Status.COMPLETED).prefetch_related(
            "payments"
        )
        cash_sales_total = Decimal("0.00")
        card_sales_total = Decimal("0.00")
        transfer_sales_total = Decimal("0.00")

        for s in completed_sales:
            if s.payment_method == Sale.PaymentMethod.MIXED:
                for p in s.payments.all():
                    if p.method == SalePayment.Method.CASH:
                        cash_sales_total += p.amount
                    elif p.method == SalePayment.Method.CARD:
                        card_sales_total += p.amount
                    elif p.method == SalePayment.Method.TRANSFER:
                        transfer_sales_total += p.amount
            elif s.payment_method == Sale.PaymentMethod.CASH:
                cash_sales_total += s.total
            elif s.payment_method == Sale.PaymentMethod.CARD:
                card_sales_total += s.total
            elif s.payment_method == Sale.PaymentMethod.TRANSFER:
                transfer_sales_total += s.total

        total_sales = cash_sales_total + card_sales_total + transfer_sales_total

        cash_refunds = sum(
            (
                r.total_refund
                for r in SaleReturn.objects.filter(
                    cash_session=self, refund_method=SaleReturn.RefundMethod.CASH
                )
            ),
            Decimal("0.00"),
        )

        cash_in = sum(
            (
                m.amount
                for m in self.movements.filter(
                    movement_type=CashMovement.MovementType.CASH_IN
                )
            ),
            Decimal("0.00"),
        )
        cash_out = sum(
            (
                m.amount
                for m in self.movements.filter(
                    movement_type=CashMovement.MovementType.CASH_OUT
                )
            ),
            Decimal("0.00"),
        )
        expected = (
            self.opening_amount + cash_sales_total + cash_in - cash_out - cash_refunds
        )
        return {
            "opening_amount": self.opening_amount,
            "cash_sales_total": cash_sales_total,
            "card_sales_total": card_sales_total,
            "transfer_sales_total": transfer_sales_total,
            "total_sales": total_sales,
            "transactions_count": completed_sales.count(),
            "cash_in_total": cash_in,
            "cash_out_total": cash_out,
            "cash_refunds_total": cash_refunds,
            "expected_cash": expected,
        }

    def __str__(self):
        return f"Caja #{self.id} - {self.store.code} ({self.get_status_display()})"


class CashMovement(models.Model):
    class MovementType(models.TextChoices):
        CASH_IN = "cash_in", "Ingreso adicional"
        CASH_OUT = "cash_out", "Retiro"

    session = models.ForeignKey(
        CashRegisterSession, on_delete=models.CASCADE, related_name="movements"
    )
    movement_type = models.CharField(max_length=16, choices=MovementType.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=255)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cash_movements"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Movimiento de caja"
        verbose_name_plural = "Movimientos de caja"
