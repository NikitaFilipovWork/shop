"""Замовлення.

Позиції зберігають «знімок» товару (назва, варіант, ціна, код Торгсофту) на момент
замовлення: якщо товар потім змінять або видалять, замовлення лишиться правильним.
"""

import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.catalog import TimestampMixin


class OrderStatus(enum.StrEnum):
    new = "new"  # створено, чекає оплати
    paid = "paid"  # оплачено (LiqPay)
    processing = "processing"  # збираємо
    shipped = "shipped"  # відправлено
    completed = "completed"  # отримано / видано
    cancelled = "cancelled"


ORDER_STATUS_LABELS = {
    OrderStatus.new: "Нове, очікує оплати",
    OrderStatus.paid: "Оплачено",
    OrderStatus.processing: "Комплектується",
    OrderStatus.shipped: "Відправлено",
    OrderStatus.completed: "Виконано",
    OrderStatus.cancelled: "Скасовано",
}


class PaymentMethod(enum.StrEnum):
    online = "online"
    cod = "cod"  # при отриманні: у магазині або накладений платіж


PAYMENT_METHOD_LABELS = {PaymentMethod.online: "Онлайн", PaymentMethod.cod: "При отриманні"}


def status_label(status: str, delivery_method: str, payment_method: str = PaymentMethod.online) -> str:
    """Самовивіз не «відправляють»: той самий крок означає «готове до видачі»."""
    if status == OrderStatus.new and payment_method == PaymentMethod.cod:
        return "Нове, підтвердити"
    if status == OrderStatus.shipped and delivery_method == DeliveryMethod.pickup:
        return "Готове до видачі"
    return ORDER_STATUS_LABELS.get(status, status)


class DeliveryMethod(enum.StrEnum):
    pickup = "pickup"
    nova_poshta = "nova_poshta"


class Order(TimestampMixin, Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Номер для людей і для Торгсофту (OrderNumber — до 10 символів).
    number: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    # Секрет для сторінки замовлення: номер легко вгадати, токен — ні.
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default=OrderStatus.new, index=True)

    customer_name: Mapped[str] = mapped_column(String(200))
    customer_phone: Mapped[str] = mapped_column(String(20), index=True)
    customer_email: Mapped[str | None] = mapped_column(String(200))
    comment: Mapped[str] = mapped_column(Text, default="")  # від покупця
    manager_note: Mapped[str] = mapped_column(Text, default="")  # для себе: домовленості
    # Номер накладної Нової Пошти: покупець бачить його на сторінці замовлення з посиланням на відстеження.
    np_ttn: Mapped[str | None] = mapped_column(String(40))

    delivery_method: Mapped[str] = mapped_column(String(20))
    np_city_ref: Mapped[str | None] = mapped_column(String(64))
    np_city_name: Mapped[str | None] = mapped_column(String(200))
    np_warehouse_ref: Mapped[str | None] = mapped_column(String(64))
    np_warehouse_name: Mapped[str | None] = mapped_column(String(300))

    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    payment_method: Mapped[str] = mapped_column(String(10), default=PaymentMethod.online, server_default="online")
    # Коли підтверджено оплату (платіжним сервісом або менеджером вручну).
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Коли надіслали лист «замовлення чекає на оплату» (надсилаємо один раз).
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Продаж уже проведено в Торгсофті. Поки ні — імпорт залишків віднімає ці штуки від числа у файлі.
    in_torgsoft: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.id"
    )
    payments: Mapped[list["Payment"]] = relationship(  # noqa: F821
        back_populates="order", cascade="all, delete-orphan", order_by="Payment.id"
    )

    @property
    def is_cod(self) -> bool:
        return self.payment_method == PaymentMethod.cod

    @property
    def delivery_text(self) -> str:
        """Куди доставити — для менеджера."""
        if self.delivery_method == DeliveryMethod.pickup:
            return "Самовивіз"
        by_hand = "" if self.np_warehouse_ref else " (вписано вручну — звірте адресу)"
        return f"Нова Пошта: {self.np_city_name}, {self.np_warehouse_name}{by_hand}"

    def __str__(self) -> str:
        return f"№{self.number}"


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    variant_id: Mapped[int | None] = mapped_column(ForeignKey("variants.id", ondelete="SET NULL"))
    product_name: Mapped[str] = mapped_column(String(500))
    variant_label: Mapped[str] = mapped_column(String(100), default="")
    sku: Mapped[str | None] = mapped_column(String(30))
    torgsoft_id: Mapped[int | None] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    qty: Mapped[int] = mapped_column(Integer)
    # Скільки штук справді списано із залишку сайту (0 — ще не списували або вже повернули).
    taken: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    order: Mapped[Order] = relationship(back_populates="items")

    def __str__(self) -> str:
        label = f" ({self.variant_label})" if self.variant_label else ""
        return f"{self.product_name}{label} × {self.qty}"
