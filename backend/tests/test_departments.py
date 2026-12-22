"""Групи Vivat стають підкатегоріями великих розділів: у меню кілька розділів, а не десятки груп."""

import pytest
from sqlalchemy import select

from app.categories import arrange, department_slug
from app.models import Category


@pytest.mark.parametrize(
    ("group", "slug"),
    [
        ("Рюкзаки і сумки Education teens", "riukzaky"),
        ("Сумки для взуття", "sumky"),
        ("Пенали і гаманці", "penaly"),
        ("Пляшки та стакани для води", "pliashky"),
        ("Термокружки", "termosy"),
        ("Гумки для олівців", "kantseliariia"),
        ("Ручки кулькові", "kantseliariia"),
        ("Стержні гелеві", "kantseliariia"),
        ("Фломастери", "kantseliariia"),
        ("Дисплей-книги", "kantseliariia"),
        ("Бейджі", "kantseliariia"),
        ("Папки з накопичувальними кільцями", "kantseliariia"),
        ("Портфелі для переміщення документів", "kantseliariia"),
        ("Настільні контейнери для сміття", "kantseliariia"),
        ("Таймери", "kantseliariia"),
        ("Ланчбокси", None),  # окремий розділ
        ("Аксесуари", None),
        ("Щось зовсім нове", None),
    ],
)
def test_department(group, slug):
    assert department_slug(group) == slug


async def test_arrange_moves_groups_into_departments(session, make_category):
    office = (await make_category("Канцелярія", "kantseliariia")).id
    pens = (await make_category("Пенали", "penaly")).id
    await make_category("Ручки гелеві", "ruchky-helevi")
    await make_category("Ланчбокси", "lanchboksy")
    await make_category("Фломастери", "flomastery", parent_id=pens)  # так вирішив менеджер
    await make_category("Рюкзаки Education", "riukzaky-education")  # свого розділу в базі немає

    connection = await session.connection()
    await connection.run_sync(arrange)
    session.expire_all()

    parents = dict((await session.execute(select(Category.slug, Category.parent_id))).all())
    assert parents["ruchky-helevi"] == office
    assert parents["lanchboksy"] is None and parents["kantseliariia"] is None
    assert parents["flomastery"] == pens
    assert parents["riukzaky-education"] is None


async def test_new_vivat_group_goes_into_department(session, make_category):
    from app.photos import _category_id

    office = await make_category("Канцелярія", "kantseliariia")
    group = await session.get(Category, await _category_id(session, "Ручки кулькові"))
    assert group.parent_id == office.id
    assert (await session.get(Category, await _category_id(session, "Ланчбокси"))).parent_id is None


async def test_facets_follow_search(client, make_product):
    """Шукаємо термос — у фільтрах лише бренди й ціни термосів."""
    await make_product("Термос", slug="t", brand="Kite", variants=[{"price": 500, "stock": 1, "color": "Синій"}])
    await make_product("Пенал", slug="p", brand="Axent", variants=[{"price": 100, "stock": 1, "color": "Рожевий"}])

    r = (await client.get("/api/products/filters", params={"q": "термос"})).json()

    assert r["brands"] == ["Kite"]
    assert [c["name"] for c in r["colors"]] == ["Синій"]
    assert float(r["min_price"]) == float(r["max_price"]) == 500


async def test_related_fills_from_same_department(client, make_category, make_product):
    """У дрібній групі один товар: добираємо схожі з сусідніх груп розділу, спершу — зі своєї."""
    office = await make_category("Канцелярія", "kantseliariia")
    gel = await make_category("Ручки гелеві", "gel", parent_id=office.id)
    ball = await make_category("Ручки кулькові", "ball", parent_id=office.id)
    other = await make_category("Термоси", "termosy")
    await make_product("Гелева 1", slug="g1", category=gel)
    await make_product("Гелева 2", slug="g2", category=gel)
    await make_product("Кулькова", slug="b1", category=ball)
    await make_product("Термос", slug="t", category=other)

    r = (await client.get("/api/products/g1/related")).json()

    assert [p["slug"] for p in r] == ["g2", "b1"]


async def test_bought_together(client, session, make_product):
    """«Разом купують»: що було в тих самих оплачених замовленнях, найчастіше — першим."""
    from app.models import Order, OrderItem, OrderStatus

    slugs = ("bag", "pen", "pencil", "rare", "gone", "hidden")
    made = {
        s: await make_product(s, slug=s, is_published=s != "hidden", variants=[{"price": 1, "stock": 0 if s == "gone" else 5}])
        for s in slugs
    }
    vid = {s: p.variants[0].id for s, p in made.items()}

    def order(n, status, *items):
        session.add(Order(
            number=str(n), token=str(n), status=status, customer_name="Т", customer_phone="+380671234567",
            delivery_method="pickup", total=1,
            items=[OrderItem(variant_id=vid[s], product_name=s, variant_label="", price=1, qty=1) for s in items],
        ))

    order(1, OrderStatus.paid, "bag", "pen", "pencil", "gone", "hidden")
    order(2, OrderStatus.completed, "bag", "pencil", "gone", "hidden")
    order(3, OrderStatus.cancelled, "bag", "rare")
    order(4, OrderStatus.new, "bag", "rare")
    await session.commit()

    r = (await client.get("/api/products/bag/together")).json()
    assert [p["slug"] for p in r] == ["pencil", "pen"]
    assert (await client.get("/api/products/nema/together")).status_code == 404
