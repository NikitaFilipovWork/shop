"""Оплата LiqPay: створення платежу, callback, списання залишку."""

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import liqpay
from app.config import settings
from app.models import Order, Payment, Variant

D = Decimal
PUBLIC, PRIVATE = "sandbox_i000", "sandbox_secret"


@pytest.fixture(autouse=True)
def liqpay_keys(monkeypatch):
    monkeypatch.setattr(settings, "liqpay_public_key", PUBLIC)
    monkeypatch.setattr(settings, "liqpay_private_key", PRIVATE)
    monkeypatch.setattr(settings, "liqpay_sandbox", True)
    monkeypatch.setattr(settings, "site_url", "https://shop.example")
    monkeypatch.setattr(settings, "api_url", "https://api.shop.example")


@pytest.fixture
async def order(client, make_product):
    product = await make_product(
        "Пенал",
        slug="penal",
        variants=[
            {"color": "Синій", "price": D("250"), "stock": 5},
            {"color": "Жовтий", "price": D("100"), "stock": 1},
        ],
    )
    blue, yellow = product.variants
    r = await client.post(
        "/api/orders",
        json={
            "customer": {"name": "Олена", "phone": "0671234567"},
            "delivery": {"method": "pickup"},
            "items": [{"variant_id": blue.id, "qty": 2}, {"variant_id": yellow.id, "qty": 1}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()  # number, token, total = 600


async def start_payment(client, order) -> dict:
    r = await client.post(f"/api/orders/{order['token']}/payment")
    assert r.status_code == 200, r.text
    return r.json()


def callback_body(params: dict, key: str = PRIVATE) -> dict:
    data = liqpay.encode(params)
    return {"data": data, "signature": liqpay.sign(data, key)}


def paid_params(liqpay_order_id: str, **over) -> dict:
    params = {
        "version": 3,
        "action": "pay",
        "status": "sandbox",
        "order_id": liqpay_order_id,
        "payment_id": 123456,
        "amount": 600,
        "currency": "UAH",
    }
    params.update(over)
    return params


async def load_order(session, number) -> Order:
    session.expire_all()
    return await session.scalar(select(Order).where(Order.number == number))


async def stocks(session) -> list[int]:
    session.expire_all()
    return [v.stock for v in await session.scalars(select(Variant).order_by(Variant.id))]


# ---------- створення платежу ----------


async def test_create_payment_returns_signed_checkout_form(client, order):
    pay = await start_payment(client, order)

    assert pay["action"] == "https://www.liqpay.ua/api/3/checkout"
    assert liqpay.verify(pay["data"], pay["signature"], PRIVATE)
    params = liqpay.decode(pay["data"])
    assert params["public_key"] == PUBLIC
    assert params["version"] == 3
    assert params["action"] == "pay"
    assert params["amount"] == 600
    assert params["currency"] == "UAH"
    assert params["language"] == "uk"
    assert params["sandbox"] == "1"
    assert liqpay.order_number_from(params["order_id"]) == order["number"]
    assert order["number"] in params["description"]
    assert params["result_url"] == f"https://shop.example/order/{order['token']}?payment=1"
    assert params["server_url"] == "https://api.shop.example/api/payments/liqpay/callback"


async def test_create_payment_saves_attempt(client, session, order):
    pay = await start_payment(client, order)

    params = liqpay.decode(pay["data"])
    payment = await session.scalar(select(Payment).where(Payment.liqpay_order_id == params["order_id"]))
    assert payment is not None
    assert payment.amount == D("600")
    assert payment.status == "created"


async def test_no_sandbox_flag_in_production(client, order, monkeypatch):
    monkeypatch.setattr(settings, "liqpay_sandbox", False)

    params = liqpay.decode((await start_payment(client, order))["data"])

    assert "sandbox" not in params


async def test_create_payment_unknown_order(client, order):
    r = await client.post("/api/orders/nope/payment")
    assert r.status_code == 404


async def test_create_payment_for_paid_order_is_refused(client, order):
    pay = await start_payment(client, order)
    await client.post(
        "/api/payments/liqpay/callback", data=callback_body(paid_params(liqpay.decode(pay["data"])["order_id"]))
    )

    r = await client.post(f"/api/orders/{order['token']}/payment")

    assert r.status_code == 409


async def test_create_payment_without_keys(client, order, monkeypatch):
    monkeypatch.setattr(settings, "liqpay_private_key", "")

    r = await client.post(f"/api/orders/{order['token']}/payment")

    assert r.status_code == 503


# ---------- callback ----------


async def test_successful_payment_marks_order_paid_and_writes_off_stock(client, session, order):
    pay = await start_payment(client, order)
    liqpay_order_id = liqpay.decode(pay["data"])["order_id"]

    r = await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(liqpay_order_id)))

    assert r.status_code == 200, r.text
    o = await load_order(session, order["number"])
    assert o.status == "paid"
    assert o.paid_at is not None
    assert await stocks(session) == [3, 0]
    payment = await session.scalar(select(Payment).where(Payment.liqpay_order_id == liqpay_order_id))
    assert payment.status == "sandbox"
    assert payment.liqpay_payment_id == "123456"
    assert '"payment_id": 123456' in payment.raw


async def test_success_status_counts_as_paid_too(client, session, order):
    pay = await start_payment(client, order)
    oid = liqpay.decode(pay["data"])["order_id"]

    await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(oid, status="success")))

    assert (await load_order(session, order["number"])).status == "paid"


async def test_sandbox_status_ignored_in_production(client, session, order, monkeypatch):
    pay = await start_payment(client, order)
    oid = liqpay.decode(pay["data"])["order_id"]
    monkeypatch.setattr(settings, "liqpay_sandbox", False)

    r = await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(oid)))

    assert r.status_code == 200
    assert (await load_order(session, order["number"])).status == "new"
    assert await stocks(session) == [5, 1]


async def test_repeated_callback_does_not_write_off_twice(client, session, order):
    pay = await start_payment(client, order)
    body = callback_body(paid_params(liqpay.decode(pay["data"])["order_id"]))

    for _ in range(3):
        r = await client.post("/api/payments/liqpay/callback", data=body)
        assert r.status_code == 200

    assert await stocks(session) == [3, 0]


async def test_bad_signature_rejected(client, session, order):
    pay = await start_payment(client, order)
    body = callback_body(paid_params(liqpay.decode(pay["data"])["order_id"]), key="hacker")

    r = await client.post("/api/payments/liqpay/callback", data=body)

    assert r.status_code == 400
    assert (await load_order(session, order["number"])).status == "new"
    assert await stocks(session) == [5, 1]


async def test_wrong_amount_does_not_mark_paid(client, session, order):
    pay = await start_payment(client, order)
    oid = liqpay.decode(pay["data"])["order_id"]

    r = await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(oid, amount=1)))

    assert r.status_code == 200
    assert (await load_order(session, order["number"])).status == "new"
    assert await stocks(session) == [5, 1]


async def test_failed_payment_keeps_order_new(client, session, order):
    pay = await start_payment(client, order)
    oid = liqpay.decode(pay["data"])["order_id"]

    r = await client.post(
        "/api/payments/liqpay/callback",
        data=callback_body(paid_params(oid, status="failure", err_description="Недостатньо коштів")),
    )

    assert r.status_code == 200
    o = await load_order(session, order["number"])
    assert o.status == "new"
    payment = await session.scalar(select(Payment).where(Payment.liqpay_order_id == oid))
    assert payment.status == "failure"
    # Після невдалої спроби можна спробувати ще раз.
    assert (await client.post(f"/api/orders/{order['token']}/payment")).status_code == 200


async def test_callback_for_unknown_payment_is_ignored(client):
    r = await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params("99999-zz")))

    assert r.status_code == 200


async def test_stock_never_goes_negative(client, session, order):
    # Поки покупець платив, жовтий пенал продали в магазині.
    yellow = (await session.scalars(select(Variant).order_by(Variant.id))).all()[1]
    yellow.stock = 0
    await session.commit()
    pay = await start_payment(client, order)

    await client.post(
        "/api/payments/liqpay/callback", data=callback_body(paid_params(liqpay.decode(pay["data"])["order_id"]))
    )

    assert (await load_order(session, order["number"])).status == "paid"
    assert await stocks(session) == [3, 0]


async def test_order_view_shows_payment_problem(client, order):
    pay = await start_payment(client, order)
    oid = liqpay.decode(pay["data"])["order_id"]
    await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(oid, status="failure")))

    body = (await client.get(f"/api/orders/{order['token']}")).json()

    assert body["status"] == "new"
    assert body["payment_status"] == "failure"


async def test_payment_for_cancelled_order_is_flagged_not_applied(client, session, order):
    pay = await start_payment(client, order)
    o = await load_order(session, order["number"])
    o.status = "cancelled"
    await session.commit()
    oid = liqpay.decode(pay["data"])["order_id"]

    r = await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(oid)))

    assert r.status_code == 200
    o = await load_order(session, order["number"])
    assert o.status == "cancelled"
    assert o.paid_at is None
    assert await stocks(session) == [5, 1]
    payment = await session.scalar(select(Payment).where(Payment.liqpay_order_id == oid))
    assert "скасован" in payment.error and "повернути" in payment.error


async def test_second_successful_payment_is_flagged_for_refund(client, session, order):
    first = liqpay.decode((await start_payment(client, order))["data"])["order_id"]
    second = liqpay.decode((await start_payment(client, order))["data"])["order_id"]

    await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(first)))
    await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(second)))

    assert await stocks(session) == [3, 0]
    p1 = await session.scalar(select(Payment).where(Payment.liqpay_order_id == first))
    p2 = await session.scalar(select(Payment).where(Payment.liqpay_order_id == second))
    assert p1.error == ""
    assert "Повторна оплата" in p2.error


async def test_repeated_callback_of_same_payment_is_not_flagged_as_double(client, session, order):
    oid = liqpay.decode((await start_payment(client, order))["data"])["order_id"]
    body = callback_body(paid_params(oid))

    await client.post("/api/payments/liqpay/callback", data=body)
    await client.post("/api/payments/liqpay/callback", data=body)

    payment = await session.scalar(select(Payment).where(Payment.liqpay_order_id == oid))
    assert payment.error == ""


async def test_variants_locked_in_id_order(order, session, monkeypatch):
    """Блокуємо рядки варіантів завжди в порядку id: інакше дві одночасні оплати
    з різним порядком товарів можуть заблокувати одна одну (deadlock у PostgreSQL)."""
    from app.services import payments as svc

    o = await session.scalar(
        select(Order).where(Order.number == order["number"]).options(selectinload(Order.items))
    )
    o.items.reverse()  # жовтий (більший id) першим
    statements = []
    real_scalars = session.scalars

    async def spy(stmt, *a, **kw):
        statements.append(stmt)
        return await real_scalars(stmt, *a, **kw)

    monkeypatch.setattr(session, "scalars", spy)
    await svc._mark_paid(session, o)

    [stmt] = statements
    sql = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "ORDER BY variants.id" in sql
    assert "FOR UPDATE" in sql
