"""Каталог як у великих магазинів: пошук, порядок видачі, актуальні ціни для кошика, схожі товари."""

from decimal import Decimal

from app.models import Order, OrderItem

D = Decimal


async def slugs(client, **params) -> list[str]:
    r = await client.get("/api/products", params=params)
    assert r.status_code == 200, r.text
    return [p["slug"] for p in r.json()["items"]]


# ---------- порядок видачі ----------


async def test_out_of_stock_goes_last_in_every_sort(client, make_product):
    await make_product("Дешевий, немає", slug="cheap-out", variants=[{"price": D("10"), "stock": 0}])
    await make_product("Дорогий", slug="expensive", variants=[{"price": D("900"), "stock": 2}])
    await make_product("Середній", slug="middle", variants=[{"price": D("100"), "stock": 5}])

    assert await slugs(client, sort="price_asc") == ["middle", "expensive", "cheap-out"]
    assert await slugs(client, sort="price_desc") == ["expensive", "middle", "cheap-out"]
    assert (await slugs(client, sort="new"))[-1] == "cheap-out"
    assert (await slugs(client))[-1] == "cheap-out"


async def test_popular_sort_uses_sales(client, session, make_product):
    """«Популярні» — що частіше купують (оплачені замовлення), а не просто нові."""
    hit = await make_product("Хіт продажів", slug="hit")
    await make_product("Новинка", slug="new-one")
    order = Order(
        number="10001",
        token="t1",
        status="paid",
        customer_name="Олена",
        customer_phone="+380671234567",
        delivery_method="pickup",
        total=D("300"),
    )
    order.items.append(OrderItem(variant_id=hit.variants[0].id, product_name="Хіт", price=D("100"), qty=3))
    session.add(order)
    await session.commit()

    assert await slugs(client, sort="popular") == ["hit", "new-one"]


async def test_featured_still_first_in_popular(client, make_product):
    await make_product("Звичайний", slug="plain")
    await make_product("Рекомендований", slug="featured", is_featured=True)
    await make_product("Ще один", slug="other")

    assert (await slugs(client))[0] == "featured"


# ---------- пошук ----------


async def test_search_words_in_any_order(client, make_product):
    await make_product("Пенал Kite Education 2 відділення", slug="penal")
    await make_product("Рюкзак Kite", slug="riukzak")

    assert await slugs(client, q="kite пенал") == ["penal"]
    assert await slugs(client, q="  ПЕНАЛ   kite ") == ["penal"]


async def test_search_by_sku_and_barcode(client, make_product):
    await make_product(
        "Термос", slug="termos", variants=[{"sku": "K22-301", "barcode": "4063276045678", "price": D("500"), "stock": 1}]
    )
    await make_product("Інше", slug="other")

    assert await slugs(client, q="K22-301") == ["termos"]
    assert await slugs(client, q="k22-301") == ["termos"]
    assert await slugs(client, q="4063276045678") == ["termos"]


async def test_search_by_brand(client, make_product):
    await make_product("Пляшка для води 500 мл", slug="bottle", brand="Kite")
    await make_product("Пляшка скляна", slug="glass", brand="Інший")

    assert await slugs(client, q="пляшка kite") == ["bottle"]


async def test_search_ignores_like_wildcards(client, make_product):
    await make_product("Пенал", slug="penal")
    assert await slugs(client, q="%") == []
    assert await slugs(client, q="_") == []


# ---------- картка в списку: купити одразу ----------


async def test_single_variant_product_exposes_variant_id(client, make_product):
    one = await make_product("Один варіант", slug="one")
    await make_product(
        "Два кольори",
        slug="two",
        variants=[{"color": "Синій", "price": D("1"), "stock": 1}, {"color": "Жовтий", "price": D("1"), "stock": 1}],
    )

    items = {p["slug"]: p for p in (await client.get("/api/products")).json()["items"]}

    assert items["one"]["variant_id"] == one.variants[0].id
    assert items["two"]["variant_id"] is None


# ---------- актуальні дані для кошика ----------


async def test_variants_endpoint_returns_current_price_and_stock(client, session, make_product):
    p = await make_product(
        "Рюкзак", slug="r", variants=[{"color": "Синій", "size": "15 л", "price": D("2399"), "stock": 3}]
    )
    hidden = await make_product("Знятий з продажу", slug="h", is_published=False)
    v = p.variants[0]

    r = await client.get("/api/variants", params=[("ids", v.id), ("ids", hidden.variants[0].id), ("ids", 99999)])

    assert r.status_code == 200
    assert r.json() == [
        {
            "id": v.id,
            "product_slug": "r",
            "name": "Рюкзак",
            "label": "Синій / 15 л",
            "price": 2399.0,
            "old_price": None,
            "stock": 3,
            "image": None,
        }
    ]


async def test_variants_endpoint_limits_ids(client):
    r = await client.get("/api/variants", params=[("ids", i) for i in range(1, 102)])
    assert r.status_code == 422


# ---------- схожі товари ----------


async def test_related_products_same_category_in_stock(client, make_category, make_product):
    bags = await make_category("Рюкзаки", "riukzaky")
    bottles = await make_category("Пляшки", "pliashky")
    await make_product("Рюкзак 1", slug="r1", category=bags)
    await make_product("Рюкзак 2", slug="r2", category=bags)
    await make_product("Рюкзак без наявності", slug="r3", category=bags, variants=[{"price": D("1"), "stock": 0}])
    await make_product("Пляшка", slug="p1", category=bottles)

    r = await client.get("/api/products/r1/related")

    assert r.status_code == 200
    assert [p["slug"] for p in r.json()] == ["r2"]


async def test_related_unknown_product_404(client):
    assert (await client.get("/api/products/nope/related")).status_code == 404


async def test_products_by_ids_for_recently_viewed(client, make_product):
    """«Ви переглядали»: браузер пам'ятає id товарів, сервер віддає актуальні ціни й наявність."""
    a = await make_product("А", slug="a")
    b = await make_product("Б", slug="b")
    hidden = await make_product("В", slug="c", is_published=False)
    await make_product("Г", slug="d")  # не переглядали

    r = await client.get("/api/products", params={"ids": f"{a.id},{b.id},{hidden.id},999,x"})

    assert r.status_code == 200
    assert [i["slug"] for i in r.json()["items"]] == ["a", "b"]  # у порядку перегляду, без прихованих


async def test_products_by_ids_garbage_returns_nothing(client, make_product):
    await make_product("А", slug="a")
    r = await client.get("/api/products", params={"ids": "x,y"})
    assert r.json()["items"] == []


# ---------- ціна в списку ----------


async def test_card_shows_price_you_can_actually_buy(client, make_product):
    """Найдешевший колір розпродано: показуємо ціну того, що є, — інакше на сторінці товару ціна «стрибне»."""
    await make_product("Рюкзак", slug="r", variants=[
        {"color": "Синій", "price": D("500"), "old_price": D("900"), "stock": 0},
        {"color": "Чорний", "price": D("800"), "stock": 2},
        {"color": "Сірий", "price": D("950"), "stock": 1},
    ])
    [item] = (await client.get("/api/products")).json()["items"]
    assert (item["price"], item["old_price"], item["price_from"]) == (800, None, True)
    # фільтр і сортування — за тією ж ціною
    assert await slugs(client, max_price=600) == []
    assert await slugs(client, min_price=700, max_price=850) == ["r"]


async def test_sold_out_card_keeps_lowest_price(client, make_product):
    await make_product("Рюкзак", slug="r", variants=[{"price": D("500"), "stock": 0}, {"price": D("800"), "stock": 0}])
    [item] = (await client.get("/api/products")).json()["items"]
    assert (item["price"], item["in_stock"]) == (500, False)


async def test_same_price_has_no_from(client, make_product):
    await make_product("Рюкзак", slug="r", variants=[{"price": D("500"), "stock": 1}, {"price": D("500"), "stock": 2}])
    assert (await client.get("/api/products")).json()["items"][0]["price_from"] is False


async def test_color_and_in_stock_mean_this_color_in_stock(client, make_product):
    await make_product("Рюкзак", slug="r", variants=[
        {"color": "Синій", "price": D("500"), "stock": 0},
        {"color": "Чорний", "price": D("500"), "stock": 2},
    ])
    assert await slugs(client, color="Синій") == ["r"]
    assert await slugs(client, color="Синій", in_stock=True) == []
    assert await slugs(client, color="Чорний", in_stock=True) == ["r"]


# ---------- категорії ----------


async def test_parent_category_includes_children(client, make_category, make_product):
    bags = await make_category("Рюкзаки", "bags", sort_order=1)
    school = await make_category("Шкільні", "school", parent_id=bags.id, sort_order=2)
    await make_product("Міський", slug="city", category=bags, brand="GoPack")
    await make_product("Шкільний", slug="kid", category=school, brand="Kite")

    assert sorted(await slugs(client, category="bags")) == ["city", "kid"]
    assert await slugs(client, category="school") == ["kid"]
    facets = (await client.get("/api/products/filters", params={"category": "bags"})).json()
    assert facets["brands"] == ["GoPack", "Kite"]


async def test_category_loop_does_not_hang(client, session, make_category, make_product):
    """Батьківську категорію менеджер вписує руками: випадкове коло не має покласти сайт."""
    a = await make_category("А", "a")
    b = await make_category("Б", "b", parent_id=a.id)
    a.parent_id = b.id
    await session.commit()
    await make_product("Товар", slug="t", category=b)
    assert await slugs(client, category="a") == ["t"]


async def test_empty_categories_are_hidden_from_menu(client, make_category, make_product):
    bags = await make_category("Рюкзаки", "bags", sort_order=1)
    school = await make_category("Шкільні", "school", parent_id=bags.id, sort_order=2)
    await make_category("Порожня", "empty", sort_order=3)
    hidden = await make_category("Лише приховані", "hidden", sort_order=4)
    await make_product("Шкільний", slug="kid", category=school)
    await make_product("Прихований", slug="x", category=hidden, is_published=False)

    assert [c["slug"] for c in (await client.get("/api/categories")).json()] == ["bags", "school"]
    sitemap = (await client.get("/sitemap.xml")).text
    assert "/catalog/school<" in sitemap and "/catalog/empty<" not in sitemap


async def test_color_circle_by_name(client, make_product):
    """У файлі Торгсофту лише назва кольору — кружечок фарбуємо за назвою; вписаний вручну код важливіший."""
    await make_product("Пенал", slug="pen", variants=[
        {"price": 1, "stock": 1, "color": "Темно-синій"},
        {"price": 1, "stock": 1, "color": "рожева"},
        {"price": 1, "stock": 1, "color": "Чорний", "color_hex": "#111111"},
        {"price": 1, "stock": 1, "color": "Асорті"},
    ])
    colors = {c["name"]: c["hex"] for c in (await client.get("/api/products")).json()["items"][0]["colors"]}
    assert colors["Темно-синій"] == "#1F2A5C" and colors["рожева"] == "#E86A92"
    assert colors["Чорний"] == "#111111" and colors["Асорті"] is None
    detail = (await client.get("/api/products/pen")).json()["variants"]
    assert [v["color_hex"] for v in detail] == ["#1F2A5C", "#E86A92", "#111111", None]
    facets = (await client.get("/api/products/filters")).json()["colors"]
    assert {c["name"]: c["hex"] for c in facets} == colors
