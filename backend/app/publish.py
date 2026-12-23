"""«Додати на сайт»: опублікувати багато прихованих товарів одним натисканням.

Готовий товар — є фото, ціна й залишок. Неготовий можна додати теж, якщо менеджер
сам його відмітить; без ціни — ніколи.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Product


@dataclass
class HiddenProduct:
    product: Product
    problems: list[str]  # порожньо — готовий

    @property
    def sellable(self) -> bool:
        return has_price(self.product)

    @property
    def price(self) -> Decimal | None:
        return min((v.price for v in self.product.variants), default=None)

    @property
    def stock(self) -> int:
        return sum(v.stock for v in self.product.variants)


def has_price(product: Product) -> bool:
    return bool(product.variants) and all(v.price > 0 for v in product.variants)


def _problems(product: Product) -> list[str]:
    problems = []
    if not has_price(product):
        problems.append("немає ціни")
    if not product.images:
        problems.append("немає фото")
    if sum(v.stock for v in product.variants) <= 0:
        problems.append("немає в наявності")
    return problems


async def hidden_products(session: AsyncSession, ids: set[int] | None = None) -> list[HiddenProduct]:
    """Приховані товари: усі або лише з переліку ids."""
    products = await session.scalars(
        select(Product)
        .where(Product.is_published.is_(False), *([Product.id.in_(ids)] if ids is not None else []))
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
        .order_by(Product.name)
    )
    return [HiddenProduct(p, _problems(p)) for p in products]


async def publish(session: AsyncSession, ids: Iterable[int]) -> int:
    count = 0
    for hidden in await hidden_products(session, set(ids)):
        if hidden.sellable:
            hidden.product.is_published = True
            count += 1
    await session.commit()
    return count
