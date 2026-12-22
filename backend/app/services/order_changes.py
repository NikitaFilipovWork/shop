"""Зміни замовлення менеджером: статус, залишок, оплата, ТТН і листи покупцю. Одні правила для всіх сторінок адмінки."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import mail
from app.models import Order, OrderItem, OrderStatus
from app.services import stock

KYIV = ZoneInfo("Europe/Kyiv")


class ChangeError(ValueError):
    """Так змінити не можна; текст — для менеджера. field — поле форми."""

    def __init__(self, text: str, field: str = "status"):
        super().__init__(text)
        self.field = field


def clean_ttn(raw) -> str | None:
    """Можна вставити з пробілами: «20 4500 1234 5678»."""
    ttn = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if len(ttn) > 20:
        raise ChangeError("ТТН Нової Пошти — 14 цифр (для міжнародних — до 20)", "np_ttn")
    return ttn or None


async def move(session: AsyncSession, order: Order, new: str) -> list[str]:
    """Залишок і оплата при переході в новий статус (сам статус записує той, хто викликав). Повертає примітки менеджеру.
    Залишок рухаємо лише на переході, щоб не порахувати двічі."""
    if new == OrderStatus.new and order.paid_at is not None:
        # Форму відкрили, поки замовлення було новим, а покупець тим часом заплатив.
        raise ChangeError("Замовлення вже оплачено. Оновіть сторінку й змініть статус ще раз")
    items = list(await session.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)))
    if new == OrderStatus.cancelled:
        await stock.give_back(session, items)  # товар повертається в залишок
        return []
    notes = []
    # При оплаті при отриманні гроші приходять наприкінці: «Комплектується» й «Відправлено» — ще не оплачено.
    got_money = new in (OrderStatus.paid, OrderStatus.completed) if order.is_cod else new in stock.HELD
    if got_money and order.paid_at is None:
        order.paid_at = datetime.now(UTC)
        notes.append(f"Оплату відмічено вручну {datetime.now(KYIV):%d.%m.%Y %H:%M}")
    if stock.holds(order, new) and not stock.holds(order, order.status):
        if shortages := await stock.take(session, items):
            notes.append(stock.shortage_note(shortages))
    return notes


async def write_to_customer(order: Order, *, new_status: str | None, new_ttn: bool) -> None:
    """Лист покупцю — лише в момент зміни. order.items мають бути завантажені."""
    if new_status == OrderStatus.cancelled:
        await mail.order_cancelled(order)
    elif new_status == OrderStatus.shipped and order.delivery_method == "pickup":
        await mail.order_ready(order)
    elif order.status == OrderStatus.shipped and order.np_ttn and (new_status or new_ttn):
        await mail.order_shipped(order)
