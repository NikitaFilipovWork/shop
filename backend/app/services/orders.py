"""Створення замовлення.

Ціни беремо з бази (не з браузера). Залишок перевіряємо, але не списуємо:
списання — після оплати (див. services/payments.py). Оплата при отриманні: резервуємо одразу.
"""

import secrets
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models import Order, OrderItem, OrderStatus, Payment, Product, Variant
from app.models.orders import PaymentMethod
from app.schemas.orders import OrderIn, StockProblem
from app.services import stock
from app.services.payments import INVOICE_LIFETIME, PENDING_STATUSES


class CashOnDeliveryOff(Exception):
    """Оплату при отриманні вимкнено в налаштуваннях."""


class NotEnoughStock(Exception):
    def __init__(self, problems: list[StockProblem]):
        self.problems = problems


def _variant_label(v: Variant) -> str:
    return " / ".join(p for p in (v.color, v.size) if p)


async def create_order(session: AsyncSession, data: OrderIn) -> Order:
    if data.payment_method == "cod" and not settings.cash_on_delivery:
        raise CashOnDeliveryOff

    wanted = Counter()
    for item in data.items:
        wanted[item.variant_id] += item.qty

    variants = {
        v.id: v
        for v in await session.scalars(
            select(Variant)
            .join(Product)
            .where(Variant.id.in_(wanted), Product.is_published.is_(True))
            .options(selectinload(Variant.product))
        )
    }

    problems = [
        StockProblem(variant_id=vid, requested=qty, available=variants[vid].stock if vid in variants else 0)
        for vid, qty in wanted.items()
        if vid not in variants or variants[vid].stock < qty
    ]
    if problems:
        raise NotEnoughStock(problems)

    order = Order(
        number=secrets.token_hex(5),  # тимчасово, нижче замінимо на послідовний
        token=secrets.token_urlsafe(24),
        status=OrderStatus.new,
        customer_name=data.customer.name,
        customer_phone=data.customer.phone,
        customer_email=data.customer.email,
        comment=data.comment.strip(),
        delivery_method=data.delivery.method,
        payment_method=data.payment_method,
        total=Decimal(0),
    )
    if data.delivery.method == "nova_poshta":
        order.np_city_ref = data.delivery.city_ref
        order.np_city_name = data.delivery.city_name
        order.np_warehouse_ref = data.delivery.warehouse_ref
        order.np_warehouse_name = data.delivery.warehouse_name

    for vid, qty in wanted.items():
        v = variants[vid]
        order.items.append(
            OrderItem(
                variant_id=v.id,
                product_name=v.product.name,
                variant_label=_variant_label(v),
                sku=v.sku,
                torgsoft_id=v.torgsoft_id,
                price=v.price,
                qty=qty,
            )
        )
    order.total = sum((i.price * i.qty for i in order.items), Decimal(0))

    if order.is_cod and await stock.take(session, order.items):
        # Між перевіркою і резервом товар забрав інший покупець.
        problems = [
            StockProblem(variant_id=i.variant_id, requested=i.qty, available=i.taken) for i in order.items if i.taken < i.qty
        ]
        await session.rollback()
        raise NotEnoughStock(problems)

    session.add(order)
    await session.flush()
    order.number = str(10000 + order.id)
    await session.commit()
    return order


async def get_order_by_token(session: AsyncSession, token: str) -> Order | None:
    return await session.scalar(select(Order).where(Order.token == token).options(selectinload(Order.items), selectinload(Order.payments)))


# Нагадуємо про оплату один раз: не одразу (може, ще платить) і не про зовсім давнє.
REMIND_AFTER = timedelta(hours=20)
REMIND_BEFORE = timedelta(days=7)


async def orders_to_remind(session: AsyncSession) -> list[Order]:
    """Неоплачені замовлення, про які ще не нагадували. Одразу позначаємо, щоб другого листа не було."""
    now = datetime.now(UTC)
    forgotten = list(
        await session.scalars(
            select(Order)
            .where(
                Order.status == OrderStatus.new,
                Order.payment_method == PaymentMethod.online,
                Order.paid_at.is_(None),
                Order.reminded_at.is_(None),
                Order.customer_email.is_not(None),
                Order.created_at < now - REMIND_AFTER,
                Order.created_at > now - REMIND_BEFORE,
            )
            .options(selectinload(Order.items))
            .with_for_update(skip_locked=True)
        )
    )
    for order in forgotten:
        order.reminded_at = now
    await session.commit()
    return forgotten


async def cancel_stale_orders(session: AsyncSession) -> list[Order]:
    """Скасувати замовлення, не оплачені за settings.unpaid_order_days днів (0 — не скасовувати).

    Залишок не чіпаємо: його списують лише при оплаті. Якщо покупець усе ж оплатить скасоване
    замовлення, менеджер отримає сповіщення «потрібно повернути кошти» (див. services/payments.py)."""
    if settings.unpaid_order_days <= 0:
        return []
    border = datetime.now(UTC) - timedelta(days=settings.unpaid_order_days)
    stale = list(
        await session.scalars(
            select(Order).where(
                Order.status == OrderStatus.new,
                Order.payment_method == PaymentMethod.online,
                Order.paid_at.is_(None),
                Order.created_at < border,
                # Відкритий рахунок: покупець, можливо, саме зараз платить.
                ~Order.payments.any(
                    Payment.status.in_(PENDING_STATUSES) & (Payment.created_at > datetime.now(UTC) - 2 * INVOICE_LIFETIME)
                ),
            )
            # Якщо саме зараз обробляється оплата цього замовлення — не чіпаємо (наступного разу).
            .with_for_update(skip_locked=True)
        )
    )
    for order in stale:
        order.status = OrderStatus.cancelled
        note = f"Скасовано автоматично: не оплачено за {settings.unpaid_order_days} дн."
        order.manager_note = f"{order.manager_note}\n{note}".strip()
    await session.commit()
    return stale
