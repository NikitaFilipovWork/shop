"""Створення замовлення.

Ціни беремо з бази (не з браузера). Залишок перевіряємо, але не списуємо:
списання — після оплати (див. services/payments.py).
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
from app.schemas.orders import OrderIn, StockProblem
from app.services.payments import INVOICE_LIFETIME, PENDING_STATUSES


class NotEnoughStock(Exception):
    def __init__(self, problems: list[StockProblem]):
        self.problems = problems


def _variant_label(v: Variant) -> str:
    return " / ".join(p for p in (v.color, v.size) if p)


async def create_order(session: AsyncSession, data: OrderIn) -> Order:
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

    session.add(order)
    await session.flush()
    order.number = str(10000 + order.id)
    await session.commit()
    return order


async def get_order_by_token(session: AsyncSession, token: str) -> Order | None:
    return await session.scalar(select(Order).where(Order.token == token).options(selectinload(Order.items), selectinload(Order.payments)))


async def cancel_stale_orders(session: AsyncSession) -> int:
    """Скасувати замовлення, не оплачені за settings.unpaid_order_days днів (0 — не скасовувати).

    Залишок не чіпаємо: його списують лише при оплаті. Якщо покупець усе ж оплатить скасоване
    замовлення, менеджер отримає сповіщення «потрібно повернути кошти» (див. services/payments.py)."""
    if settings.unpaid_order_days <= 0:
        return 0
    border = datetime.now(UTC) - timedelta(days=settings.unpaid_order_days)
    stale = list(
        await session.scalars(
            select(Order).where(
                Order.status == OrderStatus.new,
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
    return len(stale)
