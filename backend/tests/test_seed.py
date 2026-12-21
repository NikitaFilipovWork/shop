"""Скрипт тестовых товаров для разработки (до подключения Торгсофта)."""

from sqlalchemy import func, select

from app.models import Category, Product, Variant
from app.seed import seed


async def test_seed_fills_catalog(session, client):
    await seed(session)

    categories = await session.scalar(select(func.count()).select_from(Category))
    products = await session.scalar(select(func.count()).select_from(Product))
    assert categories >= 6
    assert products >= 12

    # Есть товары с несколькими цветами, со скидкой и без остатка — чтобы было что проверять на витрине.
    variants = (await session.scalars(select(Variant))).all()
    assert any(v.old_price for v in variants)
    assert any(v.stock == 0 for v in variants)

    page = (await client.get("/api/products", params={"featured": "true"})).json()
    assert page["total"] >= 4


async def test_seed_is_idempotent(session):
    await seed(session)
    await seed(session)

    assert await session.scalar(select(func.count()).select_from(Category)) == len(
        set((await session.scalars(select(Category.slug))).all())
    )
    slugs = (await session.scalars(select(Product.slug))).all()
    assert len(slugs) == len(set(slugs))
    first_count = len(slugs)
    await seed(session)
    assert await session.scalar(select(func.count()).select_from(Product)) == first_count
