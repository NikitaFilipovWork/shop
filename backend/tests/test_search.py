"""Пошук розуміє, як пишуть люди: форми слів, колір, категорію, російські слова, забуту розкладку."""

from decimal import Decimal

import pytest

from app.search import alternatives

D = Decimal


@pytest.fixture
async def shop(make_category, make_product):
    bags = await make_category("Рюкзаки", "riukzaky")
    bottles = await make_category("Пляшки для води", "pliashky")
    pencil = await make_category("Пенали", "penaly")
    await make_product("Рюкзак шкільний Kite", slug="bag", category=bags, brand="Kite",
                       variants=[{"color": "синій", "price": D("100"), "stock": 1}, {"color": "рожевий", "price": D("100"), "stock": 1}])
    await make_product("Рюкзак міський", slug="city", category=bags, variants=[{"color": "чорний", "price": D("100"), "stock": 1}])
    await make_product("Пляшка спортивна", slug="bottle", category=bottles)
    await make_product("Пенал-тубус м'який", slug="tube", category=pencil)


async def found(client, q) -> set[str]:
    r = await client.get("/api/products", params={"q": q})
    assert r.status_code == 200
    return {p["slug"] for p in r.json()["items"]}


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("рюкзаки", {"bag", "city"}),
        ("рюкзаків", {"bag", "city"}),
        ("Рюкзаком", {"bag", "city"}),
        ("шкільні рюкзаки", {"bag"}),
        ("пляшки", {"bottle"}),
        ("пляшок", {"bottle"}),
        ("пенали", {"tube"}),
        # колір
        ("синій рюкзак", {"bag"}),
        ("рюкзак рожева", {"bag"}),
        ("чорні рюкзаки", {"city"}),
        # категорія: слова «вода» в назві товару немає
        ("для води", {"bottle"}),
        # російською
        ("бутылка", {"bottle"}),
        ("школьный рюкзак", {"bag"}),
        ("рюкзак черный", {"city"}),
        # забули перемкнути розкладку
        ("h.rpfr", {"bag", "city"}),
        ("лшеу", {"bag"}),
        # різні апострофи
        ("м’який", {"tube"}),
        ("мʼякий", {"tube"}),
        # випадкове слово нічого не знаходить
        ("холодильник", set()),
        ("рюкзак холодильник", set()),
    ],
)
async def test_search_understands_people(client, shop, q, expected):
    assert await found(client, q) == expected


async def test_short_and_code_like_words_are_exact(client, make_product):
    await make_product("Термос 500 мл", slug="t500", variants=[{"sku": "AX-1204", "price": D("1"), "stock": 1}])
    await make_product("Термос 750 мл", slug="t750", variants=[{"sku": "AX-1299", "price": D("1"), "stock": 1}])
    assert await found(client, "термос 500") == {"t500"}
    assert await found(client, "AX-1204") == {"t500"}


def test_alternatives_keep_the_word_first():
    assert alternatives("рюкзаки")[0] == "рюкзак"
    assert alternatives("500") == ["500"]
