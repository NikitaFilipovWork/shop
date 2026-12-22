"""Робота менеджера: після імпорту — швидко розкласти товари по категоріях і опублікувати;
обробити замовлення (ТТН, скасування з поверненням залишку)."""

from decimal import Decimal

from sqlalchemy import select

from app.models import Order, OrderItem, Product, Variant
from app.stock_import.parser import ParsedFile, StockRow
from app.stock_import.service import import_stock
from tests.test_admin import admin_client, login  # noqa: F401 — фікстура й вхід

D = Decimal


async def products(session) -> dict[str, Product]:
    session.expire_all()
    return {p.slug: p for p in await session.scalars(select(Product))}


# ---------- масові дії з товарами ----------


async def test_bulk_publish_and_unpublish(admin_client, session, make_product):
    a = await make_product("А", slug="a", is_published=False)
    b = await make_product("Б", slug="b", is_published=False)
    c = await make_product("В", slug="c", is_published=False)
    await login(admin_client)

    r = await admin_client.post(f"/admin/product/action/publish?pks={a.id},{b.id}")
    assert r.status_code in (302, 303)
    p = await products(session)
    assert (p["a"].is_published, p["b"].is_published, p["c"].is_published) == (True, True, False)

    await admin_client.post(f"/admin/product/action/unpublish?pks={a.id}")
    assert (await products(session))["a"].is_published is False


async def test_bulk_feature(admin_client, session, make_product):
    a = await make_product("А", slug="a")
    await login(admin_client)

    await admin_client.post(f"/admin/product/action/feature?pks={a.id}")
    assert (await products(session))["a"].is_featured is True
    await admin_client.post(f"/admin/product/action/unfeature?pks={a.id}")
    assert (await products(session))["a"].is_featured is False


async def test_bulk_actions_ignore_plain_links(admin_client, session, make_product):
    """Зміни — лише кнопкою в адмінці (POST): чуже посилання, відкрите менеджером, нічого не змінить."""
    a = await make_product("А", slug="a", is_published=False)
    await login(admin_client)

    r = await admin_client.get(f"/admin/product/action/publish?pks={a.id}")

    assert r.status_code == 405
    assert (await products(session))["a"].is_published is False


async def test_too_long_ttn_shows_error(admin_client, session, make_product):
    p = await make_product("Термос", slug="t")
    order_id = (await paid_order(session, p.variants[0], 1)).id
    await login(admin_client)

    r = await admin_client.post(f"/admin/order/edit/{order_id}", data={"status": "shipped", "np_ttn": "1" * 25})

    assert r.status_code == 400
    assert "ТТН" in r.text and "14" in r.text


async def test_bulk_set_category(admin_client, session, make_category, make_product):
    pens_id = (await make_category("Пенали", "penaly")).id
    await make_category("Рюкзаки", "riukzaky")
    a = await make_product("Пенал 1", slug="a", is_published=False)
    b = await make_product("Пенал 2", slug="b", is_published=False)
    await login(admin_client)

    r = await admin_client.get(f"/admin/product/action/set-category?pks={a.id},{b.id}", follow_redirects=True)
    assert r.status_code == 200
    assert "Пенали" in r.text and "Рюкзаки" in r.text
    assert "2 товари" in r.text

    r = await admin_client.post(
        "/admin/set-category", data={"pks": f"{a.id},{b.id}", "category_id": str(pens_id), "publish": "on"}
    )
    assert r.status_code == 303
    p = await products(session)
    assert p["a"].category_id == p["b"].category_id == pens_id
    assert p["a"].is_published and p["b"].is_published


async def test_product_filters_in_ukrainian(admin_client, make_product):
    await make_product("Видимий", slug="v")
    await make_product("Прихований", slug="h", is_published=False)
    await login(admin_client)

    r = await admin_client.get("/admin/product/list?is_published=false")

    assert r.status_code == 200
    assert "Прихований" in r.text
    assert "Видимий" not in r.text
    assert "Продавати на сайті" in r.text
    assert "Ні (приховані)" in r.text and "Без фото" in r.text


async def test_product_filter_without_photos(admin_client, session, make_product):
    from app.models import ProductImage

    with_photo = await make_product("Термос-альфа", slug="f")
    session.add(ProductImage(product_id=with_photo.id, url="/media/x.jpg"))
    await session.commit()
    await make_product("Термос-бета", slug="n")
    await login(admin_client)

    r = await admin_client.get("/admin/product/list?photos=none")

    assert "Термос-бета" in r.text
    assert "Термос-альфа" not in r.text


async def test_product_filter_without_category(admin_client, make_category, make_product):
    cat = await make_category()
    await make_product("Пенал-альфа", slug="c", category=cat)
    await make_product("Пенал-бета", slug="n")
    await login(admin_client)

    r = await admin_client.get("/admin/product/list?category=none")

    assert "Пенал-бета" in r.text
    assert "Пенал-альфа" not in r.text


# ---------- імпорт: категорія підбирається сама ----------


async def test_import_guesses_category_by_name(session, make_category):
    pens = (await make_category("Пенали", "penaly")).id
    bags = (await make_category("Рюкзаки", "riukzaky")).id
    bottles = (await make_category("Пляшки для води", "pliashky")).id
    thermos = (await make_category("Термоси", "termosy")).id

    await import_stock(
        session,
        ParsedFile(
            items=[
                StockRow(line=2, sku="P1", name="Пенал-книжка KITE", price=D("250"), stock=1),
                StockRow(line=3, sku="R1", name="РЮКЗАК шкільний", price=D("2000"), stock=1),
                StockRow(line=4, sku="B1", name="Пляшка для води 500мл", price=D("200"), stock=1),
                StockRow(line=5, sku="T1", name="Термокружка 400 мл", price=D("300"), stock=1),
                StockRow(line=6, sku="X1", name="Лінійка 30 см", price=D("20"), stock=1),
            ]
        ),
        apply=True,
    )

    session.expire_all()
    rows = (await session.execute(select(Variant.sku, Product.category_id, Product.is_published).join(Product))).all()
    assert {sku: cat for sku, cat, _ in rows} == {"P1": pens, "R1": bags, "B1": bottles, "T1": thermos, "X1": None}
    assert not any(published for *_, published in rows)  # публікує все одно менеджер


# ---------- замовлення ----------


async def paid_order(session, variant: Variant, qty: int, status="paid") -> Order:
    from datetime import UTC, datetime

    order = Order(
        number="10001",
        token="tok",
        status=status,
        customer_name="Олена",
        customer_phone="+380671234567",
        delivery_method="nova_poshta",
        np_city_name="Київ",
        np_warehouse_name="Відділення №1",
        total=variant.price * qty,
        paid_at=datetime.now(UTC),
    )
    order.items.append(OrderItem(variant_id=variant.id, product_name="Т", price=variant.price, qty=qty, taken=0 if status == "new" else qty))
    session.add(order)
    await session.commit()
    return order


async def stock_of(session, variant_id) -> int:
    session.expire_all()
    return (await session.get(Variant, variant_id)).stock


async def test_cancel_paid_order_returns_stock_once(admin_client, session, make_product):
    p = await make_product("Термос", slug="t", variants=[{"price": D("500"), "stock": 3}])
    v = p.variants[0]
    order_id, variant_id = (await paid_order(session, v, 2)).id, v.id  # залишок уже списали при оплаті
    await login(admin_client)

    r = await admin_client.post(f"/admin/order/edit/{order_id}", data={"status": "cancelled", "manager_note": ""})
    assert r.status_code in (302, 303), r.text
    assert await stock_of(session, variant_id) == 5

    await admin_client.post(f"/admin/order/edit/{order_id}", data={"status": "cancelled", "manager_note": "ще раз"})
    assert await stock_of(session, variant_id) == 5  # вдруге не повертаємо

    await admin_client.post(f"/admin/order/edit/{order_id}", data={"status": "paid", "manager_note": "помилково"})
    assert await stock_of(session, variant_id) == 3  # скасування повернули — знову списали


async def test_cancel_unpaid_order_does_not_touch_stock(admin_client, session, make_product):
    p = await make_product("Термос", slug="t", variants=[{"price": D("500"), "stock": 3}])
    v = p.variants[0]
    order = await paid_order(session, v, 2, status="new")
    order.paid_at = None
    await session.commit()
    await login(admin_client)

    await admin_client.post(f"/admin/order/edit/{order.id}", data={"status": "cancelled", "manager_note": ""})

    assert await stock_of(session, v.id) == 3


async def test_ttn_shown_to_customer_with_tracking(admin_client, client, session, make_product):
    p = await make_product("Термос", slug="t", variants=[{"price": D("500"), "stock": 3}])
    order = await paid_order(session, p.variants[0], 1)
    await login(admin_client)

    r = await admin_client.post(
        f"/admin/order/edit/{order.id}",
        data={"status": "shipped", "np_ttn": " 20 4500 1234 5678 ", "manager_note": ""},
    )
    assert r.status_code in (302, 303), r.text

    body = (await client.get("/api/orders/tok")).json()
    assert body["status"] == "shipped"
    assert body["ttn"] == "20450012345678"


async def test_order_list_filter_by_status(admin_client, session, make_product):
    p = await make_product("Термос", slug="t")
    await paid_order(session, p.variants[0], 1)
    await login(admin_client)

    r = await admin_client.get("/admin/order/list?status=paid")
    assert "10001" in r.text
    r = await admin_client.get("/admin/order/list?status=shipped")
    assert "10001" not in r.text


# ---------- мова адмінки ----------


async def test_admin_interface_in_ukrainian(admin_client, make_product):
    await make_product("Термос", slug="t")
    r = await admin_client.get("/admin/login")
    assert "Пароль" in r.text and "Увійти" in r.text

    await login(admin_client)
    r = await admin_client.get("/admin/product/list")
    for word in ("Дії", "Фільтри", "Пошук", "Вийти"):
        assert word in r.text, word
    assert "Delete selected items" not in r.text


async def test_order_list_readable(admin_client, session, make_product):
    from datetime import UTC, datetime

    p = await make_product("Термос", slug="t")
    order = await paid_order(session, p.variants[0], 1)
    order.created_at = datetime(2026, 12, 21, 20, 5, 36, 921849, tzinfo=UTC)
    await session.commit()
    await login(admin_client)

    r = await admin_client.get("/admin/order/list")

    assert "21.12.2026 22:05" in r.text  # київський час, без секунд
    assert "921849" not in r.text
    assert 'class="badge' in r.text and "Оплачено" in r.text


async def test_mark_orders_as_entered_in_torgsoft(admin_client, session, make_product):
    p = await make_product("Термос", slug="t", variants=[{"price": D("500"), "stock": 3}])
    order_id = (await paid_order(session, p.variants[0], 1)).id
    await login(admin_client)

    async def flag():
        session.expire_all()
        return (await session.get(Order, order_id)).in_torgsoft

    r = await admin_client.get("/admin/order/list?torgsoft=no")
    assert "10001" in r.text and "Проведено в Торгсофті" in r.text

    r = await admin_client.post(f"/admin/order/action/torgsoft-done?pks={order_id}")
    assert r.status_code == 303
    assert "/admin/order/list" in r.headers["location"]
    assert await flag() is True
    assert ">10001<" not in (await admin_client.get("/admin/order/list?torgsoft=no")).text.replace("\n", "").replace(" ", "")

    await admin_client.post(f"/admin/order/action/torgsoft-undo?pks={order_id}")
    assert await flag() is False


async def test_publish_all_hidden_products_at_once(admin_client, session, make_category, make_product):
    """Після імпорту: одна кнопка показує на сайті всі приховані товари, без галочок."""
    cat = await make_category("Пенали", "penaly")
    await make_product("Пенал", slug="a", is_published=False, category=cat)
    await make_product("Без категорії", slug="b", is_published=False)
    await make_product("Вже на сайті", slug="c", category=cat)
    await login(admin_client)

    listing = await admin_client.get("/admin/product/list")
    assert "Показати всі на сайті" in listing.text and "/admin/publish-all" in listing.text

    page = await admin_client.get("/admin/publish-all")  # перегляд нічого не змінює
    assert "2 товари" in page.text
    assert (await products(session))["a"].is_published is False

    done = await admin_client.post("/admin/publish-all")
    assert done.status_code == 200
    assert "Готово" in done.text and "2 товари" in done.text
    assert "Без категорії: 1" in done.text  # їх видно в пошуку, але не в меню
    session.expire_all()
    assert all(p.is_published for p in (await products(session)).values())

    assert "Усі товари вже на сайті" in (await admin_client.get("/admin/publish-all")).text


async def test_publish_all_needs_login(admin_client, session, make_product):
    await make_product("Пенал", slug="a", is_published=False)
    await admin_client.post("/admin/publish-all")
    assert (await products(session))["a"].is_published is False


async def test_find_photos_button_in_product_list(admin_client, session, make_product, monkeypatch):
    """Кнопка у списку товарів шукає фото для всіх товарів без фото, навіть тих, кого вже шукали."""
    from app import photos

    started = []
    monkeypatch.setattr(photos.photo_job, "start", lambda maker, retry=False: started.append(retry) or True)
    await make_product("Пенал", slug="a")
    await login(admin_client)

    page = (await admin_client.get("/admin/product/list")).text
    assert "Знайти фото" in page
    form = page.split("Знайти фото")[0].rsplit("<form", 1)[1]
    assert "/admin/vivat-photos" in form and 'method="post"' in form
    assert 'name="action" value="retry"' in form

    r = await admin_client.post("/admin/vivat-photos", data={"action": "retry"})
    assert r.status_code == 303 and started == [True]
