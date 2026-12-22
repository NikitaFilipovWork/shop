"""API каталога: категории, список товаров с фильтрами, карточка товара."""

from decimal import Decimal

import pytest

from tests.conftest import MakeCategory, MakeProduct

D = Decimal


# ---------- Категории ----------


async def test_categories_sorted_by_sort_order(client, make_category: MakeCategory, make_product: MakeProduct):
    await make_product("Термос", category=await make_category("Термоси", "termosy", sort_order=2))
    await make_product("Рюкзак", category=await make_category("Рюкзаки", "riukzaky", sort_order=1))

    r = await client.get("/api/categories")

    assert r.status_code == 200
    assert [c["slug"] for c in r.json()] == ["riukzaky", "termosy"]
    assert r.json()[0] == {"id": r.json()[0]["id"], "name": "Рюкзаки", "slug": "riukzaky", "parent_id": None}


async def test_categories_without_visible_products_are_hidden(client, make_category, make_product):
    await make_category("Порожня", "porozhnia")
    await make_product("Прихований", category=await make_category("Таймери", "taimery"), is_published=False)

    assert (await client.get("/api/categories")).json() == []


async def test_product_detail_has_specs_and_video(client, make_product):
    await make_product("Пенал", slug="penal", specs=[{"name": "Вага, г", "value": "90"}], video_url="https://www.youtube.com/watch?v=JMey_GsJAs4")

    body = (await client.get("/api/products/penal")).json()

    assert body["specs"] == [{"name": "Вага, г", "value": "90"}]
    assert body["video_url"] == "https://www.youtube.com/watch?v=JMey_GsJAs4"


# ---------- Список товаров ----------


async def test_products_list_shape(client, make_category, make_product: MakeProduct):
    cat = await make_category()
    await make_product(
        "Рюкзак Kite",
        slug="riukzak-kite",
        category=cat,
        brand="Kite",
        variants=[
            {"color": "Синій", "color_hex": "#4C5BD4", "price": D("2399"), "old_price": D("2899"), "stock": 3},
            {"color": "Рожевий", "color_hex": "#E86A92", "price": D("2499"), "stock": 0},
        ],
    )

    r = await client.get("/api/products")

    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["page"] == 1
    assert body["page_size"] == 24
    assert body["items"] == [
        {
            "id": body["items"][0]["id"],
            "slug": "riukzak-kite",
            "name": "Рюкзак Kite",
            "brand": "Kite",
            "category_slug": "riukzaky",
            "price": 2399.0,
            "price_from": False,
            "old_price": 2899.0,
            "in_stock": True,
            "stock": 3,
            "colors": [{"name": "Синій", "hex": "#4C5BD4"}, {"name": "Рожевий", "hex": "#E86A92"}],
            "image": None,
            "is_featured": False,
            "variant_id": None,
        }
    ]


async def test_unpublished_products_are_hidden(client, make_product):
    await make_product("Видно", slug="vydno")
    await make_product("Сховано", slug="skhovano", is_published=False)

    r = await client.get("/api/products")

    assert [p["slug"] for p in r.json()["items"]] == ["vydno"]


async def test_filter_by_category(client, make_category, make_product):
    bags = await make_category("Рюкзаки", "riukzaky")
    bottles = await make_category("Пляшки", "pliashky")
    await make_product("Рюкзак", slug="r", category=bags)
    await make_product("Пляшка", slug="p", category=bottles)

    r = await client.get("/api/products", params={"category": "pliashky"})

    assert [p["slug"] for p in r.json()["items"]] == ["p"]


async def test_search_is_case_insensitive_cyrillic(client, make_product):
    await make_product("Термос 350 мл", slug="termos")
    await make_product("Пенал-тубус", slug="penal")

    r = await client.get("/api/products", params={"q": "ТЕРМОС"})

    assert [p["slug"] for p in r.json()["items"]] == ["termos"]


async def test_filter_by_price_range_uses_min_variant_price(client, make_product):
    await make_product("Дешевий", slug="cheap", variants=[{"price": D("150"), "stock": 1}])
    await make_product(
        "Середній", slug="mid", variants=[{"price": D("400"), "stock": 1}, {"price": D("900"), "stock": 1}]
    )
    await make_product("Дорогий", slug="expensive", variants=[{"price": D("2500"), "stock": 1}])

    r = await client.get("/api/products", params={"min_price": 200, "max_price": 1000})

    assert [p["slug"] for p in r.json()["items"]] == ["mid"]


async def test_filter_by_colors_any_of(client, make_product):
    await make_product("Синій", slug="blue", variants=[{"color": "Синій", "price": D("1"), "stock": 1}])
    await make_product("Рожевий", slug="pink", variants=[{"color": "Рожевий", "price": D("1"), "stock": 1}])
    await make_product("Чорний", slug="black", variants=[{"color": "Чорний", "price": D("1"), "stock": 1}])

    r = await client.get("/api/products", params=[("color", "Синій"), ("color", "Рожевий"), ("sort", "price_asc")])

    assert sorted(p["slug"] for p in r.json()["items"]) == ["blue", "pink"]


async def test_filter_by_brand(client, make_product):
    await make_product("A", slug="a", brand="Kite")
    await make_product("B", slug="b", brand="GoPack")

    r = await client.get("/api/products", params={"brand": "GoPack"})

    assert [p["slug"] for p in r.json()["items"]] == ["b"]


async def test_filter_in_stock(client, make_product):
    await make_product("Є", slug="yes", variants=[{"price": D("1"), "stock": 0}, {"price": D("1"), "stock": 2}])
    await make_product("Немає", slug="no", variants=[{"price": D("1"), "stock": 0}])

    r = await client.get("/api/products", params={"in_stock": "true"})

    assert [p["slug"] for p in r.json()["items"]] == ["yes"]


async def test_out_of_stock_product_reports_in_stock_false(client, make_product):
    await make_product("Немає", slug="no", variants=[{"price": D("1"), "stock": 0}])

    item = (await client.get("/api/products")).json()["items"][0]

    assert item["in_stock"] is False
    assert item["stock"] == 0


async def test_filter_featured(client, make_product):
    await make_product("Звичайний", slug="plain")
    await make_product("Популярний", slug="hit", is_featured=True)

    r = await client.get("/api/products", params={"featured": "true"})

    assert [p["slug"] for p in r.json()["items"]] == ["hit"]


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("price_asc", ["cheap", "mid", "expensive"]),
        ("price_desc", ["expensive", "mid", "cheap"]),
        ("new", ["expensive", "mid", "cheap"]),  # создан последним — первый
    ],
)
async def test_sorting(client, make_product, sort, expected):
    await make_product("Дешевий", slug="cheap", variants=[{"price": D("100"), "stock": 1}])
    await make_product("Середній", slug="mid", variants=[{"price": D("500"), "stock": 1}])
    await make_product("Дорогий", slug="expensive", variants=[{"price": D("900"), "stock": 1}])

    r = await client.get("/api/products", params={"sort": sort})

    assert [p["slug"] for p in r.json()["items"]] == expected


async def test_default_sort_puts_featured_first(client, make_product):
    await make_product("Перший", slug="first")
    await make_product("Хіт", slug="hit", is_featured=True)
    await make_product("Останній", slug="last")

    r = await client.get("/api/products")

    assert [p["slug"] for p in r.json()["items"]][0] == "hit"


async def test_pagination(client, make_product):
    for i in range(5):
        await make_product(f"Товар {i}", slug=f"t{i}", variants=[{"price": D(100 + i), "stock": 1}])

    r = await client.get("/api/products", params={"page": 2, "page_size": 2, "sort": "price_asc"})

    body = r.json()
    assert body["total"] == 5
    assert body["page"] == 2
    assert [p["slug"] for p in body["items"]] == ["t2", "t3"]


async def test_page_size_is_limited(client):
    r = await client.get("/api/products", params={"page_size": 1000})

    assert r.status_code == 422


async def test_unknown_sort_is_rejected(client):
    r = await client.get("/api/products", params={"sort": "random"})

    assert r.status_code == 422


# ---------- Фильтры (что показать в боковой панели) ----------


async def test_filters_facets_for_category(client, make_category, make_product):
    bags = await make_category("Рюкзаки", "riukzaky")
    other = await make_category("Пляшки", "pliashky")
    await make_product(
        "Рюкзак 1",
        slug="r1",
        category=bags,
        brand="Kite",
        variants=[
            {"color": "Синій", "color_hex": "#0000FF", "price": D("1500"), "stock": 1},
            {"color": "Рожевий", "color_hex": "#FF00FF", "price": D("1600"), "stock": 1},
        ],
    )
    await make_product(
        "Рюкзак 2",
        slug="r2",
        category=bags,
        brand="GoPack",
        variants=[{"color": "Синій", "color_hex": "#0000FF", "price": D("900"), "stock": 1}],
    )
    await make_product(
        "Пляшка",
        slug="p",
        category=other,
        brand="Tupperware",
        variants=[{"color": "Зелений", "price": D("200"), "stock": 1}],
    )

    r = await client.get("/api/products/filters", params={"category": "riukzaky"})

    assert r.status_code == 200
    assert r.json() == {
        "brands": ["GoPack", "Kite"],
        "colors": [{"name": "Рожевий", "hex": "#FF00FF"}, {"name": "Синій", "hex": "#0000FF"}],
        "min_price": 900.0,
        "max_price": 1600.0,
    }


async def test_filters_when_empty(client):
    r = await client.get("/api/products/filters")

    assert r.json() == {"brands": [], "colors": [], "min_price": None, "max_price": None}


# ---------- Карточка товара ----------


async def test_product_detail(client, make_category, make_product):
    cat = await make_category()
    await make_product(
        "Рюкзак Kite",
        slug="riukzak-kite",
        category=cat,
        brand="Kite",
        description="Каркасний рюкзак для 1–4 класу.",
        variants=[
            {
                "sku": "K25-555S-1",
                "color": "Синій",
                "color_hex": "#4C5BD4",
                "size": "15 л",
                "price": D("2399"),
                "old_price": D("2899"),
                "stock": 3,
            },
            {"sku": "K25-555S-2", "color": "Рожевий", "price": D("2399"), "stock": 0},
        ],
    )

    r = await client.get("/api/products/riukzak-kite")

    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Рюкзак Kite"
    assert body["description"] == "Каркасний рюкзак для 1–4 класу."
    assert body["brand"] == "Kite"
    assert body["category"] == {"name": "Рюкзаки", "slug": "riukzaky"}
    assert body["images"] == []
    assert [v["sku"] for v in body["variants"]] == ["K25-555S-1", "K25-555S-2"]
    first = body["variants"][0]
    assert first == {
        "id": first["id"],
        "sku": "K25-555S-1",
        "color": "Синій",
        "color_hex": "#4C5BD4",
        "size": "15 л",
        "price": 2399.0,
        "old_price": 2899.0,
        "stock": 3,
        "in_stock": True,
    }
    assert body["variants"][1]["in_stock"] is False


async def test_product_detail_unknown_is_404(client):
    r = await client.get("/api/products/nema-takoho")

    assert r.status_code == 404


async def test_product_detail_unpublished_is_404(client, make_product):
    await make_product("Сховано", slug="skhovano", is_published=False)

    r = await client.get("/api/products/skhovano")

    assert r.status_code == 404
