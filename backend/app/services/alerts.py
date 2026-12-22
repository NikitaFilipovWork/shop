"""«Повідомити, коли з'явиться»: записати прохання й забрати ті, що вже можна виконати."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Product, StockAlert, Variant


@dataclass
class BackInStock:
    email: str
    variant_id: int
    slug: str
    name: str  # «Рюкзак Kite (Синій / 15 л)»


async def subscribe(session: AsyncSession, variant_id: int, email: str) -> bool:
    """False — такого товару на сайті немає. Повторне прохання нічого не змінює."""
    found = await session.scalar(
        select(Variant.id).join(Variant.product).where(Variant.id == variant_id, Product.is_published.is_(True))
    )
    if found is None:
        return False
    session.add(StockAlert(variant_id=variant_id, email=email.lower()))
    try:
        await session.commit()
    except IntegrityError:  # уже просили
        await session.rollback()
    return True


async def take_ready(session: AsyncSession) -> list[BackInStock]:
    """Кому вже можна написати. Записи одразу видаляємо: лист буде рівно один."""
    rows = list(
        await session.scalars(
            select(StockAlert)
            .join(StockAlert.variant)
            .join(Variant.product)
            .where(Variant.stock > 0, Product.is_published.is_(True))
            .options(selectinload(StockAlert.variant).selectinload(Variant.product))
            .order_by(StockAlert.id)
            .with_for_update(skip_locked=True, of=StockAlert)
        )
    )
    ready = []
    for alert in rows:
        v = alert.variant
        label = " / ".join(filter(None, (v.color, v.size)))
        ready.append(BackInStock(alert.email, v.id, v.product.slug, f"{v.product.name} ({label})" if label else v.product.name))
        await session.delete(alert)
    await session.commit()
    return ready
