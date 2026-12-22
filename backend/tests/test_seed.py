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


async def _slugs(session):
    return set((await session.scalars(select(Product.slug))).all())


async def test_remove_samples_keeps_imported_and_own_products(session, make_product):
    """Пробні товари зникають; товари з файла Торгсофту й додані вручну лишаються."""
    from app.seed import remove_samples

    await seed(session)
    await make_product("Рюкзак з файла", slug="z-faila", variants=[{"price": 1, "stock": 1, "sku": "K1"}])
    await make_product("Доданий вручну", slug="vruchnu")

    assert await remove_samples(session) == 14

    assert await _slugs(session) == {"z-faila", "vruchnu"}
    assert await session.scalar(select(func.count()).select_from(Variant)) == 2
    assert await session.scalar(select(func.count()).select_from(Category)) >= 6  # категорії потрібні імпорту
    assert await remove_samples(session) == 0


async def test_remove_samples_spares_product_linked_to_torgsoft(session):
    """Якщо пробному товару вже дали артикул — це справжній товар, не чіпаємо."""
    from app.seed import remove_samples

    await seed(session)
    product = await session.scalar(select(Product).where(Product.slug == "sumka-bananka"))
    variant = await session.scalar(select(Variant).where(Variant.product_id == product.id))
    variant.sku = "K26-1"
    await session.commit()

    await remove_samples(session)

    assert await _slugs(session) == {"sumka-bananka"}


async def test_order_survives_sample_removal(session):
    """Пробне замовлення лишається в історії з назвою товару."""
    from app.models import Order, OrderItem
    from app.seed import remove_samples

    await seed(session)
    variant = await session.scalar(select(Variant))
    order = Order(
        number="1", token="t", customer_name="Т", customer_phone="+380671234567", delivery_method="pickup", total=1,
        items=[OrderItem(variant_id=variant.id, product_name="Рюкзак", variant_label="", price=1, qty=1)],
    )
    session.add(order)
    await session.commit()

    await remove_samples(session)

    assert (await session.scalar(select(OrderItem.product_name))) == "Рюкзак"


async def test_base_categories_only_for_empty_shop(session, make_category):
    """Імпорт сам розкладає товари по категоріях — у новому магазині вони мають бути. Свої не чіпаємо."""
    from app.seed import ensure_categories

    await ensure_categories(session)
    assert await session.scalar(select(func.count()).select_from(Category)) == 6

    for c in (await session.scalars(select(Category))).all():
        await session.delete(c)
    await session.commit()
    await make_category("Моя", "moia")
    await ensure_categories(session)
    assert await session.scalar(select(func.count()).select_from(Category)) == 1


def test_docker_starts_without_samples():
    from pathlib import Path

    root = Path(__file__).parents[2]
    assert 'SEED: "${SEED:-0}"' in (root / "docker-compose.yml").read_text()
    assert "python -m app.seed --clean" in (root / "backend/start.sh").read_text()
