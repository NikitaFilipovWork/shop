"""Без N+1: скільки б не було товарів і замовлень, сторінка робить ту саму кількість запитів до бази."""

from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import event, select

from app.models import Order, OrderItem, Payment, Product, ProductImage, StockAlert, Variant
from app.stock_import.parser import parse
from app.stock_import.service import import_stock
from tests.test_admin import admin_client, login  # noqa: F401
from tests.test_orders import order_payload

FEW, MANY = 3, 14


@contextmanager
def queries(session):
    seen = []
    engine = session.bind.sync_engine

    def record(_conn, _cursor, statement, *_args):
        # Лише читання: записи SQLAlchemy на PostgreSQL сам об'єднує в один запит, а SQLite так не вміє.
        if statement.lstrip().upper().startswith(("SELECT", "WITH")):
            seen.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", record)


@pytest.fixture
def fill(session, make_category, make_product):
    """Додає товари (два кольори, фото, своя категорія) і замовлення з усіма цими товарами."""
    made = []

    async def add(upto: int):
        dept = made[0][0] if made else await make_category("Розділ", "dept")
        while len(made) < upto:
            n = len(made)
            group = await make_category(f"Група {n}", f"group-{n}", parent_id=dept.id)
            p = await make_product(f"Товар {n}", slug=f"p{n}", category=group, is_published=n % 5 != 0, variants=[
                {"color": "Синій", "price": Decimal(100 + n), "stock": 50, "sku": f"S-{n}"},
                {"color": "Чорний", "price": Decimal(100 + n), "stock": 0, "sku": f"B-{n}"},
            ])
            session.add_all([ProductImage(product_id=p.id, url=f"https://example.com/{n}.jpg", sort_order=0),
                             StockAlert(variant_id=p.variants[1].id, email=f"u{n}@example.com")])
            made.append((dept, p))
        for n in range(upto):
            order = Order(number=str(20000 + upto * 100 + n), token=f"token-{upto}-{n}", customer_name="Олена", customer_phone="+380671234567",
                          delivery_method="pickup", total=Decimal(1), status="paid", paid_at=datetime.now(UTC))
            order.items = [OrderItem(variant_id=p.variants[0].id, product_name=p.name, price=1, qty=1, taken=1) for _d, p in made]
            session.add(order)
            await session.flush()
            session.add(Payment(order_id=order.id, reference=f"r-{upto}-{n}", amount=Decimal(1), status="failure"))
        await session.commit()
        ids = [p.id for _d, p in made]
        return {"ids": ",".join(map(str, ids)), "variants": "&".join(f"ids={p.variants[0].id}" for _d, p in made),
                "last": await session.scalar(select(Order.id).order_by(Order.id.desc()).limit(1)), "token": f"token-{upto}-0"}

    return add


PAGES = [
    "/api/categories", "/api/showcase", "/api/products", "/api/products?q=товар", "/api/products?category=dept", "/api/products?ids={ids}", "/api/products/filters",
    "/api/products/p1", "/api/products/p1/related", "/api/products/p1/together", "/api/variants?{variants}", "/api/orders/{token}",
    "/api/seo/head?path=/product/p1", "/api/seo/head?path=/catalog/dept", "/sitemap.xml", "/feed/google.xml",
    "/admin/", "/admin/orders", "/admin/orders/{last}", "/admin/products", "/admin/products?category=1", "/admin/products/2",
    "/admin/publish", "/admin/vivat-photos", "/admin/category/list", "/admin/payment/list", "/admin/stock-alert/list",
    "/admin/order/list", "/admin/order/details/{last}", "/admin/product/list", "/admin/variant/list", "/admin/product-image/list",
]


async def test_pages_do_not_query_per_row(admin_client, session, fill):
    await login(admin_client)
    counts = {}
    for size in (FEW, MANY):
        data = await fill(size)
        for page in PAGES:
            with queries(session) as seen:
                r = await admin_client.get(page.format(**data))
            assert r.status_code == 200, (page, r.status_code)
            counts.setdefault(page, []).append(len(seen))
    grew = {page: c for page, c in counts.items() if c[1] > c[0]}
    assert not grew, grew
    assert max(c[1] for c in counts.values()) <= 30, counts


async def test_order_and_admin_changes_do_not_query_per_row(admin_client, session, fill):
    await login(admin_client)
    counts = {}
    for size in (FEW, MANY):
        await fill(size)
        variants = list(await session.scalars(select(Variant).where(Variant.stock > 0).order_by(Variant.id)))
        published = [v.id for v in variants if v.product_id % 5 != 1]
        products = sorted({v.product_id for v in variants})
        save = {"action": "save"} | {f"{k}_{v.id}": s for v in variants for k, s in (
            ("price", str(700 + size)), ("was_price", "1"), ("stock", "60"), ("was_stock", str(v.stock)))}
        order = order_payload([{"variant_id": i, "qty": 1} for i in published], payment_method="cod")
        for name, call in {
            "order": lambda: admin_client.post("/api/orders", json=order),
            "save": lambda: admin_client.post("/admin/products", data=save),
            "hide": lambda: admin_client.post("/admin/products", data={"action": "bulk", "bulk": "hide", "ids": products}),
            "publish": lambda: admin_client.post("/admin/products", data={"action": "bulk", "bulk": "show", "ids": products}),
        }.items():
            with queries(session) as seen:
                r = await call()
            assert r.status_code in (201, 303), (name, r.text[:300])
            counts.setdefault(name, []).append(len(seen))
    grew = {name: c for name, c in counts.items() if c[1] > c[0]}
    assert not grew, grew


async def test_import_does_not_query_per_row(session, fill):
    selects = []
    for size in (FEW, MANY):
        await fill(size)
        known = [[f"S-{n}", f"Товар {n}", str(300 + size), str(size + n)] for n in range(size)]
        new = [[f"N-{size}-{n}", f"Пенал новий {size}-{n}", "50", "3"] for n in range(size)]
        rows = [["Артикул", "Назва товару", "Ціна роздрібна", "Залишок"], *known, *new]
        parsed = parse(rows)
        with queries(session) as seen:
            report = await import_stock(session, parsed, apply=True)
        assert report.updated >= size and report.created_products == size, report
        selects.append(len(seen))
    assert selects[1] <= selects[0], selects


async def test_related_does_not_climb_categories_one_by_one(client, session, make_category, make_product):
    """Вкладеність категорій не додає запитів: дерево читаємо один раз."""
    counts, parent = [], None
    for depth in range(4):
        parent = await make_category(f"Рівень {depth}", f"level-{depth}", parent_id=parent.id if parent else None)
        await make_product(f"Товар {depth}", slug=f"d{depth}", category=parent)
        await make_product(f"Сусід {depth}", slug=f"n{depth}", category=parent)
        with queries(session) as seen:
            r = await client.get(f"/api/products/d{depth}/related")
        assert f"n{depth}" in [p["slug"] for p in r.json()]
        counts.append(len(seen))
    assert counts[-1] == counts[0], counts


async def test_publish_reads_only_chosen_products(session, make_product):
    from app import publish

    chosen = await make_product("Обраний", slug="chosen", is_published=False)
    other = await make_product("Інший", slug="other", is_published=False)
    ids, loaded = (chosen.id, other.id), []
    session.expunge_all()

    def on_load(product, _context):
        loaded.append(product.id)

    event.listen(Product, "load", on_load)
    try:
        assert await publish.publish(session, [ids[0]]) == 1
    finally:
        event.remove(Product, "load", on_load)
    assert loaded == [ids[0]]
