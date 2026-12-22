"""Рух залишку за замовленнями сайту: списати й повернути.

OrderItem.taken — скільки штук справді списано. Повертаємо рівно стільки: якщо на складі
було менше, ніж оплатили, скасування не «намалює» зайвий товар.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Order, OrderItem, OrderStatus, Variant

# Статуси, за яких товар закріплено за покупцем (списано із залишку сайту).
HELD = (OrderStatus.paid, OrderStatus.processing, OrderStatus.shipped, OrderStatus.completed)


def holds(order: Order, status: str) -> bool:
    """Чи закріплено товар за покупцем. При оплаті при отриманні — від самого оформлення."""
    return status in HELD or (order.is_cod and status == OrderStatus.new)


@dataclass
class Shortage:
    """Товару не вистачило: його продали в магазині, поки покупець платив."""

    label: str
    missing: int

    def __str__(self) -> str:
        return f"{self.label} — {self.missing} шт."


async def _lock(session: AsyncSession, items: Iterable[OrderItem]) -> dict[int, Variant]:
    ids = {i.variant_id for i in items if i.variant_id is not None}
    # Блокуємо рядки завжди в порядку id, щоб дві одночасні оплати не заблокували одна одну.
    rows = await session.scalars(
        select(Variant)
        .where(Variant.id.in_(ids))
        .order_by(Variant.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return {v.id: v for v in rows}


async def take(session: AsyncSession, items: list[OrderItem]) -> list[Shortage]:
    """Списати товар замовлення. У мінус не йдемо; чого не вистачило — у відповіді."""
    variants = await _lock(session, items)
    shortages = []
    for item in items:
        need = item.qty - (item.taken or 0)
        if need <= 0:
            continue
        variant = variants.get(item.variant_id)
        got = min(need, max(0, variant.stock)) if variant else 0
        if variant:
            variant.stock -= got
        item.taken = (item.taken or 0) + got
        if got < need:
            label = f"{item.product_name} ({item.variant_label})" if item.variant_label else item.product_name
            shortages.append(Shortage(label, need - got))
    return shortages


async def give_back(session: AsyncSession, items: list[OrderItem]) -> None:
    """Повернути в залишок те, що було списано."""
    variants = await _lock(session, items)
    for item in items:
        if item.taken and item.variant_id in variants:
            variants[item.variant_id].stock += item.taken
        item.taken = 0


def shortage_note(shortages: list[Shortage]) -> str:
    return "Не вистачає на складі: " + "; ".join(map(str, shortages))


def add_note(old: str | None, note: str) -> str:
    return f"{old or ''}\n{note}".strip()
