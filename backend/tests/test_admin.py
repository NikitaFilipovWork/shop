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
    monkeypatch.setattr(admin, "session_maker", factory)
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
    assert saved.manager_note.startswith("ТТН 20450000000000")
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


# ---------- Фото з Vivat ----------


@pytest.fixture
def fresh_photo_job(monkeypatch):
    from app import photos

    job = photos.PhotoJob()
    monkeypatch.setattr(photos, "photo_job", job)
    return job


def vivat_with(sku: str):
    import httpx2

    def handler(request):
        path = request.url.path
        if path == "/filter":
            return httpx2.Response(200, text=f'<tr data-attr-product="1"><th>Артикул</th><td>{sku}</td></tr>')
        if path == "/product/1":
            return httpx2.Response(200, text='<a href="/images/800x800/image/LKImages/a_01.jpg">')
        if path.endswith(".jpg"):
            from tests.images import JPEG

            return httpx2.Response(200, content=JPEG)
        return httpx2.Response(404)

    return httpx2.MockTransport(handler)


async def test_vivat_photos_page_requires_login(admin_client):
    r = await admin_client.get("/admin/vivat-photos")
    assert r.status_code in (302, 303)


async def test_vivat_photos_page_lists_products_without_photos(admin_client, session, make_product, fresh_photo_job):
    from datetime import UTC, datetime

    searched = await make_product("Брелок", slug="b", variants=[{"sku": "HP25-3001-1", "price": Decimal("140"), "stock": 1}])
    searched.photo_search_at = datetime.now(UTC)
    await make_product("Пенал новий", slug="n", variants=[{"sku": "N-1", "price": Decimal("99"), "stock": 1}])
    await session.commit()
    await login(admin_client)

    r = await admin_client.get("/admin/vivat-photos")

    assert r.status_code == 200
    assert "Дані з Vivat" in r.text
    assert "Брелок" in r.text and "HP25-3001-1" in r.text
    assert f"/admin/product-photos/{searched.id}" in r.text  # додати фото вручну
    assert "Шукати ще раз" in r.text


async def test_vivat_photos_retry_button(admin_client, session, make_product, fresh_photo_job, monkeypatch):
    from datetime import UTC, datetime

    from app import vivat

    product = await make_product("Брелок", slug="b", variants=[{"sku": "HP25-3001-1", "price": Decimal("140"), "stock": 1}])
    product.photo_search_at = datetime.now(UTC)
    await session.commit()
    monkeypatch.setattr(vivat, "transport", vivat_with("hp25-3001-1"))
    await login(admin_client)

    r = await admin_client.post("/admin/vivat-photos", data={"action": "retry"}, follow_redirects=True)
    await fresh_photo_job.task

    assert r.status_code == 200
    assert fresh_photo_job.report.found == 1
    r = await admin_client.get("/admin/vivat-photos")
    assert "знайдено на Vivat: <b>1</b>" in r.text


async def test_import_apply_starts_photo_search(admin_client, session, fresh_photo_job, monkeypatch):
    from app import vivat

    monkeypatch.setattr(settings, "vivat_photos", True)
    monkeypatch.setattr(vivat, "transport", vivat_with("new-1"))
    await login(admin_client)

    r = await admin_client.post(
        "/admin/import-stock",
        data={"action": "apply"},
        files={"file": ("stan.xlsx", stock_xlsx([["Артикул", "Назва", "Залишок", "Ціна"], ["NEW-1", "Пенал", 3, 250]]), XLSX)},
    )
    await fresh_photo_job.task

    assert "/admin/vivat-photos" in r.text
    assert fresh_photo_job.report.found == 1


async def test_import_check_does_not_start_photo_search(admin_client, fresh_photo_job, monkeypatch):
    monkeypatch.setattr(settings, "vivat_photos", True)
    await login(admin_client)

    await admin_client.post(
        "/admin/import-stock",
        data={"action": "check"},
        files={"file": ("stan.xlsx", stock_xlsx([["Артикул", "Залишок"], ["K-1", 2]]), XLSX)},
    )

    assert fresh_photo_job.task is None


# ---------- Фото товару вручну ----------

from tests.images import JPEG, PNG  # noqa: E402


async def images_of(session, product_id):
    from app.models import ProductImage

    session.expire_all()
    return list(
        await session.scalars(
            select(ProductImage).where(ProductImage.product_id == product_id).order_by(ProductImage.sort_order)
        )
    )


async def test_product_photos_page_requires_login(admin_client, make_product):
    product = await make_product("Пенал", slug="p")
    r = await admin_client.get(f"/admin/product-photos/{product.id}")
    assert r.status_code in (302, 303)


async def test_upload_photos_for_color(admin_client, session, make_product, media_dir):
    product = await make_product(
        "Пенал",
        slug="p",
        variants=[
            {"sku": "P-1", "color": "Синій", "price": Decimal("99"), "stock": 1},
            {"sku": "P-2", "color": "Рожевий", "price": Decimal("99"), "stock": 1},
        ],
    )
    pink_id = product.variants[1].id
    await login(admin_client)

    r = await admin_client.post(
        f"/admin/product-photos/{product.id}",
        data={"action": "upload", "variant_id": str(pink_id)},
        files=[("files", ("a.jpg", JPEG, "image/jpeg")), ("files", ("b.png", PNG, "image/png"))],
        follow_redirects=True,
    )

    assert r.status_code == 200
    images = await images_of(session, product.id)
    assert [(i.variant_id, i.sort_order) for i in images] == [(pink_id, 0), (pink_id, 1)]
    for image in images:
        assert image.url in r.text  # фото видно на сторінці
        assert (media_dir / image.url.removeprefix("/media/")).exists()


async def test_upload_not_a_photo_shows_error(admin_client, session, make_product):
    product = await make_product("Пенал", slug="p")
    await login(admin_client)

    r = await admin_client.post(
        f"/admin/product-photos/{product.id}",
        data={"action": "upload", "variant_id": ""},
        files=[("files", ("price.xlsx", b"PK\x03\x04 not a photo", "application/octet-stream"))],
    )

    assert "price.xlsx" in r.text and "Це не фото" in r.text
    assert await images_of(session, product.id) == []


async def test_delete_and_reorder_photos(admin_client, session, make_product, media_dir):
    from app import media
    from app.models import ProductImage

    product = await make_product("Пенал", slug="p")
    urls = [media.save_image(product.id, JPEG) for _ in range(3)]
    session.add_all(ProductImage(product_id=product.id, url=u, sort_order=n) for n, u in enumerate(urls))
    await session.commit()
    product_id = product.id
    first_id, _, third_id = [i.id for i in await images_of(session, product_id)]
    await login(admin_client)

    await admin_client.post(f"/admin/product-photos/{product_id}", data={"action": "up", "image_id": str(third_id)})
    assert [i.url for i in await images_of(session, product_id)] == [urls[0], urls[2], urls[1]]

    await admin_client.post(f"/admin/product-photos/{product_id}", data={"action": "delete", "image_id": str(first_id)})
    assert [i.url for i in await images_of(session, product_id)] == [urls[2], urls[1]]
    assert not (media_dir / urls[0].removeprefix("/media/")).exists()


async def test_product_admin_links_to_photos_page(admin_client, make_product):
    product = await make_product("Пенал", slug="p")
    await login(admin_client)

    r = await admin_client.get(f"/admin/product/details/{product.id}")
    assert f"/admin/product-photos/{product.id}" in r.text
    r = await admin_client.get("/admin/product/list")
    assert f"/admin/product-photos/{product.id}" in r.text


async def test_import_page_shows_site_sales(admin_client, session, make_product):
    from app.models import Order, OrderItem

    p = await make_product("Термос", slug="t", variants=[{"sku": "T-1", "price": Decimal("500"), "stock": 1}])
    order = Order(number="10009", token="x", status="paid", customer_name="О", customer_phone="+380671234567",
                  delivery_method="pickup", total=Decimal("500"))
    order.items.append(OrderItem(variant_id=p.variants[0].id, product_name="Термос", price=Decimal("500"), qty=1, taken=1))
    session.add(order)
    await session.commit()
    await login(admin_client)

    r = await admin_client.post(
        "/admin/import-stock",
        data={"action": "check"},
        files={"file": ("s.csv", "Артикул;Залишок\nT-1;2\n".encode(), "text/csv")},
    )

    assert "ще не проведені в Торгсофті" in r.text
    assert "№10009" in r.text


async def test_category_parent_is_chosen_from_list(admin_client, session, make_category):
    """Батьківську категорію обирають зі списку, а не вписують номер."""
    from app.models import Category

    parent = await make_category("Рюкзаки", "bags")
    child = await make_category("Шкільні", "school")
    child_id, parent_id = child.id, parent.id
    await login(admin_client)

    page = await admin_client.get(f"/admin/category/edit/{child_id}")
    assert f'value="{parent_id}"' in page.text and "Рюкзаки" in page.text

    r = await admin_client.post(
        f"/admin/category/edit/{child_id}",
        data={"name": "Шкільні", "slug": "school", "parent": str(parent_id), "sort_order": "1"},
    )
    assert r.status_code == 302, r.text
    session.expire_all()
    assert (await session.get(Category, child_id)).parent_id == parent_id


# ---------- Додати на сайт ----------


async def with_photo(session, product):
    from app.models import ProductImage

    session.add(ProductImage(product_id=product.id, url="/media/x.jpg", sort_order=0))
    await session.commit()
    return product


async def published(session) -> set[str]:
    session.expire_all()
    return set(await session.scalars(select(Product.name).where(Product.is_published.is_(True))))


def item(price="100", stock=5):
    return [{"price": Decimal(price), "stock": stock}]


async def test_publish_page_requires_login(admin_client):
    r = await admin_client.get("/admin/publish")
    assert r.status_code in (302, 303)
    r = await admin_client.post("/admin/publish", data={"ids": "1"})
    assert r.status_code in (302, 303)


async def test_publish_page_splits_ready_and_not_ready(admin_client, session, make_product, fresh_photo_job):
    import re

    ready = await with_photo(session, await make_product("Готовий", slug="a", is_published=False))
    no_photo = await make_product("Без фото", slug="b", is_published=False)
    no_stock = await with_photo(session, await make_product("Скінчився", slug="c", variants=item(stock=0), is_published=False))
    await make_product("Уже на сайті", slug="d")
    ids = ready.id, no_photo.id, no_stock.id
    await login(admin_client)

    r = await admin_client.get("/admin/publish")

    boxes = dict(re.findall(r'<input[^>]*name="ids" value="(\d+)"([^>]*)>', r.text))
    assert {int(i) for i in boxes} == set(ids)
    assert "checked" in boxes[str(ids[0])]  # готові відмічені одразу — досить одного натискання
    assert "checked" not in boxes[str(ids[1])] and "checked" not in boxes[str(ids[2])]
    assert "немає фото" in r.text and "немає в наявності" in r.text
    assert "Уже на сайті" not in r.text


async def test_publish_selected(admin_client, session, make_product, fresh_photo_job):
    a = await with_photo(session, await make_product("А", slug="a", is_published=False))
    b = await make_product("Б без фото", slug="b", is_published=False)  # менеджер відмітив сам
    await with_photo(session, await make_product("В не відмічений", slug="c", is_published=False))
    free = await make_product("Г без ціни", slug="d", variants=item(price="0"), is_published=False)
    data = {"ids": [str(a.id), str(b.id), str(free.id), "999999", "сміття"]}
    await login(admin_client)

    r = await admin_client.post("/admin/publish", data=data, follow_redirects=True)

    assert await published(session) == {"А", "Б без фото"}  # за нуль гривень не продаємо
    assert "Додано на сайт: <b>2</b>" in r.text


async def test_publish_nothing_selected(admin_client, session, make_product, fresh_photo_job):
    await with_photo(session, await make_product("А", slug="a", is_published=False))
    await login(admin_client)

    r = await admin_client.post("/admin/publish", data={}, follow_redirects=True)

    assert r.status_code == 200
    assert await published(session) == set()


async def test_import_result_links_to_publish(admin_client, session):
    await login(admin_client)

    r = await admin_client.post(
        "/admin/import-stock",
        data={"action": "apply"},
        files={"file": ("stan.xlsx", stock_xlsx([["Артикул", "Назва", "Залишок", "Ціна"], ["N-1", "Пенал", 3, 250]]), XLSX)},
    )

    assert "Додати товари на сайт" in r.text
