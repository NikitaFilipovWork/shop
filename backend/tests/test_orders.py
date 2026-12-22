"""Оформлення замовлення: POST /api/orders і перегляд за секретним токеном."""

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models import Order, Variant

D = Decimal


def order_payload(items, **over):
    body = {
        "customer": {"name": "Олена Петренко", "phone": "067 123 45 67", "email": "olena@example.com"},
        "delivery": {
            "method": "nova_poshta",
            "city_ref": "city-1",
            "city_name": "Київ",
            "warehouse_ref": "wh-1",
            "warehouse_name": "Відділення №1",
        },
        "comment": "",
        "items": items,
    }
    body.update(over)
    return body


@pytest.fixture
async def kite(make_product):
    return await make_product(
        "Рюкзак Kite",
        slug="kite",
        variants=[
            {"sku": "K-1", "color": "Синій", "size": "15 л", "price": D("2399"), "stock": 3, "torgsoft_id": 501},
            {"sku": "K-2", "color": "Чорний", "size": "15 л", "price": D("2399"), "stock": 0},
        ],
    )


async def test_create_order(client, session, kite):
    blue = kite.variants[0]

    r = await client.post("/api/orders", json=order_payload([{"variant_id": blue.id, "qty": 2}]))

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "new"
    assert body["total"] == 4798.0
    assert len(body["number"]) <= 10  # обмеження OrderNumber у Торгсофті
    assert len(body["token"]) >= 20

    session.expire_all()
    order = await session.scalar(
        select(Order).where(Order.number == body["number"]).options(selectinload(Order.items))
    )
    assert order.customer_phone == "+380671234567"
    assert order.delivery_method == "nova_poshta"
    assert order.np_warehouse_name == "Відділення №1"
    [item] = order.items
    # Знімок товару на момент замовлення: назва/ціна не зміняться, якщо товар потім відредагують.
    assert (item.product_name, item.variant_label, item.sku, item.price, item.qty, item.torgsoft_id) == (
        "Рюкзак Kite", "Синій / 15 л", "K-1", D("2399"), 2, 501,
    )


async def test_price_comes_from_database_not_from_client(client, kite):
    r = await client.post(
        "/api/orders", json=order_payload([{"variant_id": kite.variants[0].id, "qty": 1, "price": 1}])
    )

    assert r.json()["total"] == 2399.0


async def test_order_does_not_change_stock_before_payment(client, session, kite):
    variant_id = kite.variants[0].id
    await client.post("/api/orders", json=order_payload([{"variant_id": variant_id, "qty": 2}]))

    session.expire_all()
    v = await session.get(Variant, variant_id)
    assert v.stock == 3


async def test_not_enough_stock(client, kite):
    blue, black = kite.variants

    r = await client.post(
        "/api/orders",
        json=order_payload([{"variant_id": blue.id, "qty": 5}, {"variant_id": black.id, "qty": 1}]),
    )

    assert r.status_code == 409
    problems = {p["variant_id"]: p for p in r.json()["detail"]["items"]}
    assert problems[blue.id]["available"] == 3
    assert problems[black.id]["available"] == 0


async def test_unknown_or_unpublished_variant(client, make_product):
    hidden = await make_product("Сховано", slug="hidden", is_published=False)

    for variant_id in (99999, hidden.variants[0].id):
        r = await client.post("/api/orders", json=order_payload([{"variant_id": variant_id, "qty": 1}]))
        assert r.status_code == 409
        assert r.json()["detail"]["items"][0]["available"] == 0


async def test_same_variant_twice_is_merged(client, kite):
    v = kite.variants[0].id
    r = await client.post("/api/orders", json=order_payload([{"variant_id": v, "qty": 2}, {"variant_id": v, "qty": 2}]))

    assert r.status_code == 409  # 2 + 2 > 3


@pytest.mark.parametrize(
    "phone",
    ["0671234567", "+380671234567", "380671234567", "+38 (067) 123-45-67", "067-123-45-67"],
)
async def test_phone_formats_accepted(client, session, kite, phone):
    payload = order_payload([{"variant_id": kite.variants[0].id, "qty": 1}])
    payload["customer"]["phone"] = phone

    r = await client.post("/api/orders", json=payload)

    assert r.status_code == 201, r.text


@pytest.mark.parametrize("phone", ["12345", "+1 202 555 0100", "067123456", "телефон"])
async def test_bad_phone_rejected(client, kite, phone):
    payload = order_payload([{"variant_id": kite.variants[0].id, "qty": 1}])
    payload["customer"]["phone"] = phone

    r = await client.post("/api/orders", json=payload)

    assert r.status_code == 422


async def test_validation(client, kite):
    v = kite.variants[0].id
    cases = [
        order_payload([]),  # порожній кошик
        order_payload([{"variant_id": v, "qty": 0}]),
        order_payload([{"variant_id": v, "qty": 1}], customer={"name": " ", "phone": "0671234567"}),
        order_payload([{"variant_id": v, "qty": 1}], delivery={"method": "nova_poshta"}),  # без відділення
        order_payload([{"variant_id": v, "qty": 1}], delivery={"method": "teleport"}),
    ]
    for body in cases:
        r = await client.post("/api/orders", json=body)
        assert r.status_code == 422, body


async def test_pickup_needs_no_address_and_email_optional(client, session, kite):
    r = await client.post(
        "/api/orders",
        json=order_payload(
            [{"variant_id": kite.variants[0].id, "qty": 1}],
            customer={"name": "Іван", "phone": "0501112233"},
            delivery={"method": "pickup"},
        ),
    )

    assert r.status_code == 201, r.text
    order = await session.scalar(select(Order).where(Order.number == r.json()["number"]))
    assert order.delivery_method == "pickup"
    assert order.customer_email is None


async def test_order_numbers_are_unique(client, kite):
    numbers = set()
    for _ in range(3):
        r = await client.post("/api/orders", json=order_payload([{"variant_id": kite.variants[0].id, "qty": 1}]))
        numbers.add(r.json()["number"])
    assert len(numbers) == 3


async def test_get_order_by_token(client, kite):
    created = (
        await client.post("/api/orders", json=order_payload([{"variant_id": kite.variants[0].id, "qty": 1}]))
    ).json()

    r = await client.get(f"/api/orders/{created['token']}")

    assert r.status_code == 200
    body = r.json()
    assert body["number"] == created["number"]
    assert body["status"] == "new"
    assert body["total"] == 2399.0
    assert body["items"] == [
        {
            "variant_id": kite.variants[0].id,
            "product_name": "Рюкзак Kite",
            "variant_label": "Синій / 15 л",
            "price": 2399.0,
            "qty": 1,
        }
    ]
    assert body["delivery"] == {"method": "nova_poshta", "city_name": "Київ", "warehouse_name": "Відділення №1"}


async def test_order_not_found_by_number(client, kite):
    created = (
        await client.post("/api/orders", json=order_payload([{"variant_id": kite.variants[0].id, "qty": 1}]))
    ).json()

    # За номером (його легко вгадати) замовлення не видно — лише за секретним токеном.
    assert (await client.get(f"/api/orders/{created['number']}")).status_code == 404


async def test_np_address_typed_by_hand(client, session, kite):
    """Довідник Нової Пошти не відповідав: приймаємо вписане вручну, а менеджер бачить, що адресу треба звірити."""
    from app import notifications

    payload = order_payload([{"variant_id": kite.variants[0].id, "qty": 1}])
    payload["delivery"] = {"method": "nova_poshta", "city_ref": None, "city_name": " Львів ", "warehouse_ref": "", "warehouse_name": "№5"}
    r = await client.post("/api/orders", json=payload)
    assert r.status_code == 201, r.text
    order = await session.scalar(select(Order).options(selectinload(Order.items)))
    assert (order.np_city_name, order.np_city_ref, order.np_warehouse_ref) == ("Львів", None, None)
    assert "Львів, №5 (вписано вручну — звірте адресу)" in notifications.new_order(order)

    payload["delivery"]["warehouse_name"] = "   "
    assert (await client.post("/api/orders", json=payload)).status_code == 422
