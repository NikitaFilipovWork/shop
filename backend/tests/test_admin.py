"""Админка: вход по логину/паролю, товары, галочки «на сайте» и «на главной»."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.config import settings
from app.main import admin
from app.models import Product


@pytest.fixture
async def admin_client(client, session, monkeypatch):
    """Клиент админки: её разделы работают с тестовой базой, логин/пароль — тестовые."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    factory = async_sessionmaker(session.bind, expire_on_commit=False)
    for view in admin.views:
        monkeypatch.setattr(view, "session_maker", factory, raising=False)
    monkeypatch.setattr(settings, "admin_username", "manager")
    monkeypatch.setattr(settings, "admin_password", "s3cret-pass")
    return client


async def login(client, username="manager", password="s3cret-pass"):
    return await client.post("/admin/login", data={"username": username, "password": password})


async def test_admin_requires_login(admin_client):
    r = await admin_client.get("/admin/")

    assert r.status_code in (302, 303)
    assert r.headers["location"].endswith("/admin/login")


async def test_wrong_password_does_not_log_in(admin_client):
    r = await login(admin_client, password="wrong")

    assert r.status_code == 400
    r = await admin_client.get("/admin/")
    assert r.status_code in (302, 303)


async def test_login_without_configured_password_is_refused(admin_client, monkeypatch):
    monkeypatch.setattr(settings, "admin_password", "")

    r = await login(admin_client, password="")

    assert r.status_code == 400


async def test_logout(admin_client):
    await login(admin_client)
    await admin_client.get("/admin/logout")

    r = await admin_client.get("/admin/")
    assert r.status_code in (302, 303)


async def test_products_list_in_ukrainian(admin_client, make_product):
    await make_product("Термос 350 мл", slug="termos")
    await login(admin_client)

    r = await admin_client.get("/admin/product/list")

    assert r.status_code == 200
    assert "Термос 350 мл" in r.text
    assert "Товари" in r.text


async def test_sections_available(admin_client):
    await login(admin_client)

    for path in ("/admin/category/list", "/admin/product/list", "/admin/variant/list", "/admin/product-image/list"):
        r = await admin_client.get(path)
        assert r.status_code == 200, path


async def test_publish_and_feature_product_from_admin(admin_client, session, make_category, make_product):
    cat = await make_category()
    product = await make_product("Рюкзак", slug="riukzak", category=cat, is_published=False)
    product_id = product.id
    await login(admin_client)

    r = await admin_client.post(
        f"/admin/product/edit/{product_id}",
        data={
            "name": "Рюкзак Kite",
            "slug": "riukzak",
            "category": str(cat.id),
            "brand": "Kite",
            "description": "Опис",
            "is_published": "y",
            "is_featured": "y",
            "save": "Save",
        },
    )

    assert r.status_code in (302, 303), r.text[:500]
    session.expire_all()
    saved = await session.scalar(select(Product).where(Product.id == product_id))
    assert saved.is_published is True
    assert saved.is_featured is True
    assert saved.name == "Рюкзак Kite"
    # Поиск на сайте должен находить товар по новому названию.
    assert saved.name_search == "рюкзак kite"

    # И товар сразу виден покупателю.
    r = await admin_client.get("/api/products", params={"q": "kite"})
    assert [p["slug"] for p in r.json()["items"]] == ["riukzak"]


async def test_variant_price_edit(admin_client, session, make_product):
    product = await make_product(
        "Пляшка", slug="pliashka", variants=[{"color": "Синій", "price": Decimal("349"), "stock": 4}]
    )
    variant = product.variants[0]
    await login(admin_client)

    r = await admin_client.post(
        f"/admin/variant/edit/{variant.id}",
        data={
            "product": str(product.id),
            "color": "Синій",
            "color_hex": "#4C5BD4",
            "size": "500 мл",
            "price": "299",
            "old_price": "349",
            "stock": "4",
            "sku": "",
            "barcode": "",
            "save": "Save",
        },
    )

    assert r.status_code in (302, 303), r.text[:500]
    item = (await admin_client.get("/api/products")).json()["items"][0]
    assert item["price"] == 299.0
    assert item["old_price"] == 349.0


async def test_related_objects_shown_by_name(admin_client, make_category, make_product):
    cat = await make_category("Термоси", "termosy")
    await make_product("Термос 350 мл", slug="termos", category=cat, variants=[{"color": "Синій", "size": "350 мл", "price": Decimal("599"), "stock": 1}])
    await login(admin_client)

    products = (await admin_client.get("/admin/product/list")).text
    variants = (await admin_client.get("/admin/variant/list")).text

    assert "&lt;Category" not in products and "<Category" not in products
    assert "Термоси" in products
    assert "Термос 350 мл" in variants
    assert "&lt;Product" not in variants


# ---------- Замовлення ----------


async def make_order(client, product):
    r = await client.post(
        "/api/orders",
        json={
            "customer": {"name": "Олена Петренко", "phone": "0671234567"},
            "delivery": {"method": "nova_poshta", "city_ref": "c", "city_name": "Київ", "warehouse_ref": "w", "warehouse_name": "Відділення №1"},
            "items": [{"variant_id": product.variants[0].id, "qty": 2}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def order_id(session, number):
    from app.models import Order

    return await session.scalar(select(Order.id).where(Order.number == number))


async def test_orders_list_and_details(admin_client, session, make_product):
    product = await make_product("Термос 350 мл", slug="termos", variants=[{"color": "Сірий", "price": Decimal("599"), "stock": 5}])
    order = await make_order(admin_client, product)
    await login(admin_client)

    listing = (await admin_client.get("/admin/order/list")).text
    assert order["number"] in listing
    assert "Олена Петренко" in listing
    assert "Нове, очікує оплати" in listing

    details = (await admin_client.get(f"/admin/order/details/{await order_id(session, order['number'])}")).text
    assert "Термос 350 мл (Сірий) × 2" in details
    assert "+380671234567" in details
    assert "Відділення №1" in details


async def test_change_order_status(admin_client, session, make_product):
    product = await make_product("Термос", slug="termos", variants=[{"price": Decimal("599"), "stock": 5}])
    order = await make_order(admin_client, product)
    oid = await order_id(session, order["number"])
    await login(admin_client)

    r = await admin_client.post(f"/admin/order/edit/{oid}", data={"status": "shipped", "manager_note": "ТТН 20450000000000", "save": "Save"})

    assert r.status_code in (302, 303), r.text[:500]
    r = await admin_client.get(f"/api/orders/{order['token']}")
    assert r.json()["status"] == "shipped"
    from app.models import Order

    session.expire_all()
    saved = await session.get(Order, oid)
    assert saved.manager_note == "ТТН 20450000000000"
    assert saved.comment == ""  # коментар покупця не зачеплено


async def test_orders_cannot_be_created_or_deleted_in_admin(admin_client):
    await login(admin_client)

    assert (await admin_client.get("/admin/order/create")).status_code != 200
    listing = (await admin_client.get("/admin/order/list")).text
    assert "/admin/order/create" not in listing


async def test_order_details_show_payment_attempts(admin_client, session, make_product):
    from app.models import Order, Payment

    product = await make_product("Термос", slug="termos", variants=[{"price": Decimal("599"), "stock": 5}])
    order = await make_order(admin_client, product)
    oid = await order_id(session, order["number"])
    session.add(
        Payment(
            order_id=oid,
            provider="mono",
            reference="10001-aaa111",
            amount=Decimal("1198"),
            status="failure",
            error="Недостатньо коштів",
        )
    )
    await session.commit()
    await login(admin_client)

    details = (await admin_client.get(f"/admin/order/details/{oid}")).text

    assert "Спроби оплати" in details
    assert "10001-aaa111" in details
    assert "monobank" in details
    assert "не вдалася" in details
    assert "Недостатньо коштів" in details
    assert "Оплачено о" in details


async def test_payments_are_read_only_in_admin(admin_client, session, make_product):
    from app.models import Payment

    product = await make_product("Термос", slug="termos", variants=[{"price": Decimal("599"), "stock": 5}])
    order = await make_order(admin_client, product)
    oid = await order_id(session, order["number"])
    session.add(Payment(order_id=oid, reference="10001-bbb222", amount=Decimal("1198"), status="sandbox", raw='{"status": "sandbox"}'))
    await session.commit()
    await login(admin_client)

    listing = (await admin_client.get("/admin/payment/list")).text
    assert "10001-bbb222" in listing
    assert "оплачено (тестовий режим)" in listing
    assert (await admin_client.get("/admin/payment/create")).status_code != 200
    assert "/admin/payment/edit/" not in listing


# ---------- Імпорт залишків ----------


def stock_xlsx(rows):
    import io

    from openpyxl import Workbook

    wb = Workbook()
    for row in rows:
        wb.active.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def stock_of(session, sku):
    from app.models import Variant

    session.expire_all()
    return await session.scalar(select(Variant.stock).where(Variant.sku == sku))


async def test_import_page_requires_login(admin_client):
    r = await admin_client.get("/admin/import-stock")
    assert r.status_code in (302, 303)


async def test_import_page_form(admin_client):
    await login(admin_client)

    r = await admin_client.get("/admin/import-stock")

    assert r.status_code == 200
    assert "Імпорт залишків" in r.text
    assert 'type="file"' in r.text
    assert "Перевірити" in r.text


async def test_import_check_then_apply(admin_client, session, make_product):
    import re

    await make_product("Рюкзак", slug="r", variants=[{"sku": "K-1", "color": "Синій", "price": Decimal("100"), "stock": 1}])
    await login(admin_client)
    content = stock_xlsx([["Артикул", "Назва", "Залишок", "Ціна"], ["K-1", "Рюкзак", 8, 120], ["NEW-1", "Пенал новий", 3, 250]])

    r = await admin_client.post(
        "/admin/import-stock",
        data={"action": "check"},
        files={"file": ("stan.xlsx", content, XLSX)},
    )

    assert r.status_code == 200, r.text
    assert "Перевірка: нічого не збережено" in r.text
    assert "Рюкзак / Синій" in r.text
    assert "Пенал новий" in r.text
    assert await stock_of(session, "K-1") == 1

    # Файл уже перевірено: «Застосувати» працює без повторного вибору файла.
    token = re.search(r'name="content_b64" value="([^"]+)"', r.text).group(1)
    r = await admin_client.post(
        "/admin/import-stock", data={"action": "apply", "content_b64": token, "filename": "stan.xlsx"}
    )

    assert "Застосовано" in r.text
    assert await stock_of(session, "K-1") == 8
    from app.models import Product

    new = await session.scalar(select(Product).where(Product.name == "Пенал новий"))
    assert new is not None and new.is_published is False


async def test_import_zero_missing(admin_client, session, make_product):
    await make_product("Рюкзак", slug="r", variants=[
        {"sku": "K-1", "price": Decimal("100"), "stock": 1},
        {"sku": "GONE", "price": Decimal("100"), "stock": 5},
    ])
    await login(admin_client)

    await admin_client.post(
        "/admin/import-stock",
        data={"action": "apply", "zero_missing": "on"},
        files={"file": ("stan.xlsx", stock_xlsx([["Артикул", "Залишок"], ["K-1", 2]]), XLSX)},
    )

    assert await stock_of(session, "GONE") == 0


async def test_import_bad_file_shows_error(admin_client):
    await login(admin_client)

    r = await admin_client.post(
        "/admin/import-stock",
        data={"action": "check"},
        files={"file": ("stan.xlsx", stock_xlsx([["Назва", "Ціна"], ["Пенал", 1]]), XLSX)},
    )

    assert r.status_code == 200
    assert "Не знайдено рядок заголовків" in r.text


async def test_import_without_file(admin_client):
    await login(admin_client)

    r = await admin_client.post("/admin/import-stock", data={"action": "check"})

    assert "Оберіть файл" in r.text


async def test_import_link_in_menu(admin_client):
    await login(admin_client)
    r = await admin_client.get("/admin/order/list")
    assert "/admin/import-stock" in r.text
