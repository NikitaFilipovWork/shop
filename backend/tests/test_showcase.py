"""Вітрина головної: великі розділи з кількістю й товарами в наявності (для набору «Зберіть рюкзак»)."""

from decimal import Decimal

import pytest

from app.models import ProductImage


@pytest.fixture
def photo(session):
    async def add(product, url="https://example.com/a.jpg", **kw):
        session.add(ProductImage(product_id=product.id, url=url, **kw))
        await session.commit()

    return add


async def showcase(client):
    r = await client.get("/api/showcase")
    assert r.status_code == 200
    return {c["slug"]: c for c in r.json()["categories"]}


async def test_departments_count_and_items_include_subcategories(client, make_category, make_product, photo):
    dept = await make_category("Канцелярія", "kantseliariia")
    pens = await make_category("Ручки", "ruchky", parent_id=dept.id)
    await photo(await make_product("Ручка", slug="pen", category=pens))
    await photo(await make_product("Папка", slug="folder", category=dept))
    await make_category("Порожня", "empty")

    data = await showcase(client)
    assert list(data) == ["kantseliariia"]  # підкатегорії й порожні розділи — не плитки
    assert data["kantseliariia"]["name"] == "Канцелярія"
    assert data["kantseliariia"]["count"] == 2
    assert {i["slug"] for i in data["kantseliariia"]["items"]} == {"pen", "folder"}


async def test_only_buyable_items_with_photo(client, make_category, make_product, photo):
    cat = await make_category()
    await photo(await make_product("Є", slug="ok", category=cat))
    await photo(await make_product("Немає", slug="sold", category=cat, variants=[{"price": Decimal(5), "stock": 0}]))
    await photo(await make_product("Схований", slug="hidden", category=cat, is_published=False))
    await make_product("Без фото", slug="nophoto", category=cat)

    c = (await showcase(client))["riukzaky"]
    assert [i["slug"] for i in c["items"]] == ["ok"]
    assert c["count"] == 3  # стільки покаже сама категорія: усі опубліковані


async def test_offer_is_cheapest_variant_in_stock_with_its_photo(client, session, make_category, make_product, photo):
    p = await make_product("Рюкзак", slug="r", category=await make_category(), variants=[
        {"color": "Синій", "price": Decimal(50), "stock": 0},
        {"color": "Чорний", "size": "15 л", "price": Decimal(90), "old_price": Decimal(120), "stock": 2},
        {"color": "Сірий", "price": Decimal(99), "stock": 9},
    ])
    black = p.variants[1].id
    await photo(p, "https://example.com/all.jpg")
    await photo(p, "https://example.com/black.jpg", variant_id=black, sort_order=1)

    item = (await showcase(client))["riukzaky"]["items"][0]
    assert item["offer"] == {
        "variant_id": black, "label": "Чорний / 15 л", "price": 90.0, "old_price": 120.0, "stock": 2,
        "image": "https://example.com/black.jpg", "photo": "https://example.com/black.jpg",
    }


async def test_items_are_limited_and_popular_first(client, make_category, make_product, photo):
    cat = await make_category()
    for n in range(20):
        await photo(await make_product(f"Рюкзак {n}", slug=f"r{n}", category=cat, is_featured=n == 3))
    c = (await showcase(client))["riukzaky"]
    assert c["count"] == 20
    assert len(c["items"]) == 16
    assert c["items"][0]["slug"] == "r3"


async def test_empty_shop(client):
    assert (await client.get("/api/showcase")).json() == {"categories": []}
