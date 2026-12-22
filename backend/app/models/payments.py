"""Спроби оплати (monopay або LiqPay). Одне замовлення може мати кілька спроб (якщо перша не вдалася)."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.catalog import TimestampMixin

PROVIDER_LABELS = {"mono": "monobank", "liqpay": "LiqPay"}

PAYMENT_STATUS_LABELS = {
    "created": "форма відкрита, оплати ще немає",
    "success": "оплачено",
    "sandbox": "оплачено (тестовий режим)",
    "failure": "не вдалася",
    "error": "не вдалася (помилка)",
    "reversed": "повернено",
    "processing": "обробляється",
    "hold": "кошти заблоковано",
    "expired": "час на оплату минув",
}


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20), default="liqpay")  # mono | liqpay
    # Наш номер спроби «10001-a1b2c3»: order_id у LiqPay, reference у monopay.
    reference: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Номер рахунку в платіжній системі (invoiceId у monopay).
    provider_invoice_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    # Сторінка оплати monobank: повторний клік «Оплатити» веде на той самий рахунок, а не створює другий.
    page_url: Mapped[str | None] = mapped_column(String(500))
    # created — форма відкрита; далі статус від LiqPay: success, sandbox, failure, error, reversed…
    status: Mapped[str] = mapped_column(String(30), default="created")
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    provider_payment_id: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str] = mapped_column(Text, default="")
    # Час зміни статусу за даними платіжної системи: старіші вебхуки ігноруємо.
    provider_modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw: Mapped[str] = mapped_column(Text, default="")  # останній callback як є, для розборів

    order: Mapped["Order"] = relationship(back_populates="payments")  # noqa: F821

    @property
    def provider_label(self) -> str:
        return PROVIDER_LABELS.get(self.provider, self.provider)

    def __str__(self) -> str:
        text = f"{self.provider_label} {self.reference}: {PAYMENT_STATUS_LABELS.get(self.status, self.status)}"
        return f"{text} ({self.error})" if self.error else text
