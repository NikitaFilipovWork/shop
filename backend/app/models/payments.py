"""Спроби оплати через LiqPay. Одне замовлення може мати кілька спроб (якщо перша не вдалася)."""

from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.catalog import TimestampMixin


PAYMENT_STATUS_LABELS = {
    "created": "форма відкрита, оплати ще немає",
    "success": "оплачено",
    "sandbox": "оплачено (тестовий режим)",
    "failure": "не вдалася",
    "error": "не вдалася (помилка)",
    "reversed": "повернено",
}


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    liqpay_order_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # created — форма відкрита; далі статус від LiqPay: success, sandbox, failure, error, reversed…
    status: Mapped[str] = mapped_column(String(30), default="created")
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    liqpay_payment_id: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str] = mapped_column(Text, default="")
    raw: Mapped[str] = mapped_column(Text, default="")  # останній callback як є, для розборів

    order: Mapped["Order"] = relationship(back_populates="payments")  # noqa: F821

    def __str__(self) -> str:
        text = f"{self.liqpay_order_id}: {PAYMENT_STATUS_LABELS.get(self.status, self.status)}"
        return f"{text} ({self.error})" if self.error else text
