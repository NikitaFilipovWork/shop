"""Зручна адмінка: замовлення по кроках, товар з ціною, залишком і фото в одному місці."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from app import mail
from app.models import Order, Product, ProductImage, Variant
from tests import images as real
from tests.test_admin import admin_client, login  # noqa: F401
from tests.test_orders import kite, order_payload  # noqa: F401

D = Decimal


@pytest.fixture
async def manager(admin_client):
    await login(admin_client)
    return admin_client


@pytest.fixture
def letters(monkeypatch):
    sent = []
    for name in ("order_shipped", "order_ready", "order_cancelled"):
        async def fake(order, name=name):
            sent.append((name, order.number))
        monkeypatch.setattr(mail, name, fake)
    return sent


async def place(client, session, variant_id, qty=1, method="cod", pickup=False) -> Order:
    over = {"delivery": {"method": "pickup"}} if pickup else {}
    r = await client.post("/api/orders", json=order_payload([{"variant_id": variant_id, "qty": qty}], payment_method=method, **over))
    assert r.status_code == 201, r.text
    return await session.scalar(select(Order).where(Order.number == r.json()["number"]))


async def fresh(session, model, pk):
    session.expire_all()
    return await session.get(model, pk)


async def step(client, order_id, was, to, **data):
    return await client.post(f"/admin/orders/{order_id}", data={"action": "status", "from": was, "to": to, **data}, follow_redirects=True)


@pytest.mark.parametrize("path", ["/admin/orders", "/admin/orders/1", "/admin/products", "/admin/products/1", "/admin/products/new"])
async def test_pages_need_login(admin_client, path):
    for r in (await admin_client.get(path), await admin_client.post(path, data={})):
        assert r.status_code in (302, 303) and r.headers["location"].endswith("/login"), path


async def test_menu_has_only_daily_sections(manager):
    page = (await manager.get("/admin/orders")).text
    menu = page.split('id="navbar-menu"')[1].split("</nav>")[0]
    for path in ("/admin/orders", "/admin/products", "/admin/import-stock", "/admin/publish"):
        assert f'{path}"' in menu, path
    for path in ("/admin/variant/list", "/admin/product-image/list", "/admin/product/list", "/admin/order/list"):
        assert path not in menu, path


# ---------- Замовлення ----------


async def test_order_goes_step_by_step(manager, session, kite, letters):
    order = await place(manager, session, kite.variants[0].id)
    oid, number = order.id, order.number
    listing = (await manager.get("/admin/orders")).text
    assert number in listing and f"/admin/orders/{oid}" in listing and "Нове, підтвердити" in listing

    page = (await manager.get(f"/admin/orders/{oid}")).text
    assert 'href="tel:+380' in page and kite.name in page
    assert "Покупець підтвердив" in page and "Скасувати замовлення" in page

    page = (await step(manager, oid, "new", "processing")).text
    assert "Комплектується" in page and "ТТН" in page
    page = (await step(manager, oid, "processing", "shipped", np_ttn="20 4500 1234 5678")).text
    assert "20450012345678" in page
    assert letters == [("order_shipped", number)]
    assert (await fresh(session, Order, oid)).paid_at is None
    await step(manager, oid, "shipped", "completed")
    order = await fresh(session, Order, oid)
    assert order.status == "completed" and order.paid_at is not None


async def test_cancel_returns_stock(manager, session, kite, letters):
    vid = kite.variants[0].id
    before = kite.variants[0].stock
    order = await place(manager, session, vid, qty=2)
    oid = order.id
    await step(manager, oid, "new", "cancelled")
    assert (await fresh(session, Variant, vid)).stock == before
    assert letters[0][0] == "order_cancelled"


async def test_double_click_or_stale_page_changes_nothing(manager, session, kite, letters):
    order = await place(manager, session, kite.variants[0].id)
    oid = order.id
    await step(manager, oid, "new", "processing")
    page = (await step(manager, oid, "new", "cancelled")).text  # стара вкладка
    assert "вже змінилося" in page
    assert (await fresh(session, Order, oid)).status == "processing" and letters == []


async def test_unknown_status_is_refused(manager, session, kite):
    oid = (await place(manager, session, kite.variants[0].id)).id
    await step(manager, oid, "new", "hacked")
    assert (await fresh(session, Order, oid)).status == "new"


async def test_bad_ttn_is_not_saved(manager, session, kite, letters):
    oid = (await place(manager, session, kite.variants[0].id)).id
    await step(manager, oid, "new", "processing")
    page = (await step(manager, oid, "processing", "shipped", np_ttn="1" * 25)).text
    assert "14 цифр" in page
    assert (await fresh(session, Order, oid)).status == "processing" and letters == []


async def test_pickup_order_is_ready_without_ttn(manager, session, kite, letters):
    oid = (await place(manager, session, kite.variants[0].id, pickup=True)).id
    page = (await step(manager, oid, "new", "processing")).text
    assert "Готове до видачі" in page and 'name="np_ttn"' not in page
    await step(manager, oid, "processing", "shipped")
    assert letters[0][0] == "order_ready"


async def test_note_ttn_and_torgsoft_saved_together(manager, session, kite, letters):
    oid = (await place(manager, session, kite.variants[0].id)).id
    await step(manager, oid, "new", "processing")
    await step(manager, oid, "processing", "shipped")
    assert letters == []  # без ТТН листа немає
    await manager.post(f"/admin/orders/{oid}", data={"action": "details", "np_ttn": "20450012345678", "manager_note": "Подзвонити", "in_torgsoft": "on"})
    order = await fresh(session, Order, oid)
    assert (order.np_ttn, order.manager_note, order.in_torgsoft) == ("20450012345678", "Подзвонити", True)
    assert [n for n, _ in letters] == ["order_shipped"]


async def test_orders_tabs_and_search(manager, session, kite):
    vid = kite.variants[0].id
    first = await place(manager, session, vid)
    second = await place(manager, session, vid)
    one, two = first.number, second.number
    await step(manager, first.id, "new", "cancelled")
    page = (await manager.get("/admin/orders?stage=new")).text
    assert f"№{two}" in page and f"№{one}" not in page
    page = (await manager.get("/admin/orders?stage=cancelled")).text
    assert f"№{one}" in page and f"№{two}" not in page
    page = (await manager.get(f"/admin/orders?q={one}")).text  # пошук — серед усіх, і скасованих
    assert f"№{one}" in page and f"№{two}" not in page
    assert "Знайдено: 2" in (await manager.get("/admin/orders", params={"q": "067 123"})).text
    assert "Знайдено: 0" in (await manager.get("/admin/orders", params={"q": "немає такого"})).text


async def test_mark_done_in_torgsoft(manager, session, kite):
    oid = (await place(manager, session, kite.variants[0].id)).id
    await step(manager, oid, "new", "processing")
    assert "Знайдено: 1" in (await manager.get("/admin/orders?stage=torgsoft")).text
    await manager.post("/admin/orders", data={"ids": [str(oid)]})
    assert (await fresh(session, Order, oid)).in_torgsoft is True


async def test_missing_order_goes_to_list(manager):
    r = await manager.get("/admin/orders/999")
    assert r.status_code == 303 and r.headers["location"].endswith("/admin/orders")


# ---------- Товари ----------


async def test_products_list_shows_price_stock_and_photo(manager, session, make_product):
    p = await make_product("Термос", slug="termos", variants=[{"price": D("599"), "stock": 7, "sku": "K22-301"}])
    session.add(ProductImage(product_id=p.id, url="https://example.com/a.jpg"))
    await session.commit()
    page = (await manager.get("/admin/products")).text
    for text in ("Термос", 'value="599"', 'value="7"', "K22-301", "https://example.com/a.jpg", f"/admin/products/{p.id}"):
        assert text in page, text


async def test_edit_price_and_stock_in_list(manager, session, make_product):
    p = await make_product("Термос", slug="termos", variants=[{"price": D("599"), "stock": 7}])
    v = p.variants[0].id
    r = await manager.post(
        "/admin/products",
        data={"action": "save", f"price_{v}": "649,50", f"was_price_{v}": "599", f"stock_{v}": "5", f"was_stock_{v}": "7"},
        follow_redirects=True,
    )
    assert "Збережено" in r.text
    saved = await fresh(session, Variant, v)
    assert (saved.price, saved.stock) == (D("649.50"), 5)


async def test_sale_during_editing_is_not_overwritten(manager, session, make_product):
    """Поки менеджер правив ціну, на сайті купили одну штуку: старий залишок зі сторінки її не «повертає»."""
    p = await make_product("Термос", slug="termos", variants=[{"price": D("599"), "stock": 7}])
    v = p.variants[0].id
    p.variants[0].stock = 6
    await session.commit()
    form = {"action": "save", f"price_{v}": "649", f"was_price_{v}": "599", f"was_stock_{v}": "7"}
    await manager.post("/admin/products", data=form | {f"stock_{v}": "7"})
    saved = await fresh(session, Variant, v)
    assert (saved.price, saved.stock) == (D("649.00"), 6)
    r = await manager.post("/admin/products", data=form | {f"was_price_{v}": "649", f"stock_{v}": "10"}, follow_redirects=True)
    assert "залишок уже змінився" in r.text
    assert (await fresh(session, Variant, v)).stock == 6


@pytest.mark.parametrize(("field", "bad"), [("price", "0"), ("price", "abc"), ("price", "-5"), ("price", "NaN"), ("price", "999999999999"),
                                           ("stock", "-1"), ("stock", "1.5"), ("stock", ""), ("stock", "99999999999")])
async def test_bad_numbers_are_refused(manager, session, make_product, field, bad):
    p = await make_product("Термос", slug="termos", variants=[{"price": D("599"), "stock": 7}])
    v = p.variants[0].id
    was = {"price": "599", "stock": "7"}[field]
    r = await manager.post("/admin/products", data={"action": "save", f"{field}_{v}": bad, f"was_{field}_{v}": was}, follow_redirects=True)
    assert "Не збережено" in r.text
    saved = await fresh(session, Variant, v)
    assert (saved.price, saved.stock) == (D("599"), 7)


async def test_products_filters(manager, session, make_product, make_category):
    dept = await make_category("Канцелярія", "kants")
    group = await make_category("Ручки", "ruchky", parent_id=dept.id)
    await make_product("Ручка синя", slug="r", category=group, variants=[{"price": D("10"), "stock": 0, "sku": "RS-1", "barcode": "4820000"}])
    await make_product("Схований пенал", slug="p", is_published=False)
    find = lambda **q: manager.get("/admin/products", params=q)  # noqa: E731
    for query, yes, no in (
        ({"show": "hidden"}, "Схований пенал", "Ручка синя"),
        ({"show": "site"}, "Ручка синя", "Схований пенал"),
        ({"show": "out"}, "Ручка синя", "Схований пенал"),
        ({"category": dept.id}, "Ручка синя", "Схований пенал"),
        ({"q": "СИНЯ ручка"}, "Ручка синя", "Схований пенал"),
        ({"q": "rs-1"}, "Ручка синя", "Схований пенал"),
        ({"q": "4820000"}, "Ручка синя", "Схований пенал"),
    ):
        page = (await find(**query)).text
        assert yes in page and no not in page, query


async def test_bulk_hide_and_category(manager, session, make_product, make_category):
    cat = await make_category()
    a, b = await make_product("А", slug="a"), await make_product("Б", slug="b")
    ids = [a.id, b.id]
    cid = cat.id
    await manager.post("/admin/products", data={"action": "bulk", "bulk": "hide", "ids": ids})
    assert not (await fresh(session, Product, ids[0])).is_published
    await manager.post("/admin/products", data={"action": "bulk", "bulk": f"category:{cid}", "ids": ids})
    assert (await fresh(session, Product, ids[1])).category_id == cid
    await manager.post("/admin/products", data={"action": "bulk", "bulk": "show", "ids": [ids[0]]})
    assert (await fresh(session, Product, ids[0])).is_published and not (await fresh(session, Product, ids[1])).is_published


async def test_product_without_price_is_not_shown_on_site(manager, session, make_product):
    p = await make_product("Без ціни", slug="n", is_published=False, variants=[{"price": D("0"), "stock": 3}])
    r = await manager.post("/admin/products", data={"action": "bulk", "bulk": "show", "ids": [p.id]}, follow_redirects=True)
    assert "без ціни" in r.text
    assert not (await fresh(session, Product, p.id)).is_published


def product_form(p, **over):
    v = p.variants[0]
    return {
        "action": "save", "name": p.name, "category_id": "", "brand": "", "description": "", "video_url": "", "specs": "", "is_published": "on",
        f"price_{v.id}": "100", f"was_price_{v.id}": "100", f"stock_{v.id}": "5", f"was_stock_{v.id}": "5",
        f"old_price_{v.id}": "", f"sku_{v.id}": "", f"barcode_{v.id}": "", f"color_{v.id}": "", f"size_{v.id}": "",
    } | over


async def test_everything_about_product_on_one_page(manager, session, make_product, make_category):
    cat = await make_category()
    p = await make_product("Рюкзак", slug="r")
    pid, vid, cid = p.id, p.variants[0].id, cat.id
    page = (await manager.get(f"/admin/products/{pid}")).text
    for name in ("name", "category_id", f"price_{vid}", f"stock_{vid}", "files", "specs"):
        assert f'name="{name}"' in page, name

    r = await manager.post(
        f"/admin/products/{pid}",
        data=product_form(p, **{"name": "Рюкзак Kite", "category_id": str(cid), "brand": "Kite", "description": "Легкий",
                                "specs": "Вага, г: 790\nКолір: синій: темний\n", f"price_{vid}": "1200", f"old_price_{vid}": "1500", f"sku_{vid}": "K-1"}),
        follow_redirects=True,
    )
    assert "Збережено" in r.text
    saved = await fresh(session, Product, pid)
    assert (saved.name, saved.name_search, saved.category_id, saved.brand, saved.description) == ("Рюкзак Kite", "рюкзак kite", cid, "Kite", "Легкий")
    assert saved.specs == [{"name": "Вага, г", "value": "790"}, {"name": "Колір", "value": "синій: темний"}]
    v = await fresh(session, Variant, vid)
    assert (v.price, v.old_price, v.sku, v.stock) == (D("1200"), D("1500"), "K-1", 5)


async def test_error_saves_nothing_and_keeps_typed_text(manager, session, make_product):
    p = await make_product("Рюкзак", slug="r")
    pid, vid = p.id, p.variants[0].id
    r = await manager.post(f"/admin/products/{pid}", data=product_form(p, **{"name": "Нова назва", f"price_{vid}": "abc"}))
    assert "Не збережено" in r.text and 'value="Нова назва"' in r.text
    assert (await fresh(session, Product, pid)).name == "Рюкзак"


async def test_add_color_to_product(manager, session, make_product):
    p = await make_product("Рюкзак", slug="r")
    pid = p.id
    await manager.post(f"/admin/products/{pid}", data=product_form(p, color_new="Синій", price_new="150", stock_new="3"))
    rows = list(await session.scalars(select(Variant).where(Variant.product_id == pid).order_by(Variant.id)))
    assert [(v.color, v.price, v.stock) for v in rows][1:] == [("Синій", D("150"), 3)]


async def test_photos_on_product_page(manager, session, make_product):
    p = await make_product("Рюкзак", slug="r")
    pid = p.id
    await manager.post(f"/admin/products/{pid}", data={"action": "upload"}, files=[("files", ("a.jpg", real.JPEG, "image/jpeg"))])
    image = await session.scalar(select(ProductImage).where(ProductImage.product_id == pid))
    assert image.url in (await manager.get(f"/admin/products/{pid}")).text
    r = await manager.post(f"/admin/products/{pid}", data={"action": "upload"}, files=[("files", ("a.txt", b"hello", "text/plain"))], follow_redirects=True)
    assert "Це не фото" in r.text
    await manager.post(f"/admin/products/{pid}", data={"action": "delete", "image_id": str(image.id)})
    assert await session.scalar(select(ProductImage.id).where(ProductImage.product_id == pid)) is None


async def test_new_product(manager, session, make_product):
    await make_product("Пенал", slug="penal")
    r = await manager.post("/admin/products/new", data={"name": "Пенал", "price": "250", "stock": "4", "sku": "P-1", "category_id": ""})
    p = await session.scalar(select(Product).where(Product.slug != "penal"))
    assert r.status_code == 303 and r.headers["location"].endswith(f"/admin/products/{p.id}")
    assert p.name == "Пенал" and not p.is_published  # спершу фото, потім на сайт
    r = await manager.post("/admin/products/new", data={"name": "", "price": "", "stock": ""})
    assert "Не збережено" in r.text


# ---------- Головна й завантаження товарів ----------


async def test_home_speaks_plainly(manager, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "smtp_host", "")
    page = (await manager.get("/admin/")).text
    assert "Листи покупцям" in page
    before, technical = page.split("Для того, хто налаштовує сервер", 1)
    assert "SMTP_HOST" not in before and ".env" not in before  # технічне — лише в згорнутому блоці
    assert "SMTP_HOST" in technical


async def test_import_is_three_steps(manager):
    for path in ("/admin/import-stock", "/admin/vivat-photos", "/admin/publish"):
        page = (await manager.get(path)).text
        for title in ("1. Файл з Торгсофту", "2. Фото й дані з Vivat", "3. Показати на сайті"):
            assert title in page, (path, title)
        assert page.count('aria-current="step"') == 1, path


async def test_note_survives_status_change_and_search_is_safe(manager, session, kite):
    oid = (await place(manager, session, kite.variants[0].id)).id
    await manager.post(f"/admin/orders/{oid}", data={"action": "details", "manager_note": "<script>x</script>"})
    page = (await step(manager, oid, "new", "processing")).text
    assert "<script>x</script>" not in page and "&lt;script&gt;x" in page
    for q in ("%", "_", "'", "№"):
        for path in ("/admin/orders", "/admin/products"):
            assert (await manager.get(path, params={"q": q, "page": "99999"})).status_code == 200


async def test_product_page_can_be_saved_many_colors(manager, session, make_product):
    """Повідомлення про помилки живе в cookie: навіть із багатьма довгими назвами воно має дійти."""
    form = {"action": "save"}
    for n in range(12):
        p = await make_product("Дуже довга назва товару " * 8 + str(n), slug=f"p{n}")
        v = p.variants[0].id
        form |= {f"price_{v}": "abc", f"was_price_{v}": "1"}
    r = await manager.post("/admin/products", data=form)
    assert max(len(c) for c in r.headers.get_list("set-cookie")) < 4096
    assert "і ще 9" in (await manager.get("/admin/products")).text
