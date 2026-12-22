"""Оплата при отриманні: товар резервується одразу, гроші — коли замовлення видано."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app import dashboard, mail, notifications
from app.config import Settings, production_problems, settings
from app.models import Order, Variant
from app.services.orders import cancel_stale_orders, orders_to_remind
from app.stock_import.parser import parse
from app.stock_import.service import import_stock
from tests.test_admin import admin_client, login  # noqa: F401
from tests.test_orders import kite, order_payload  # noqa: F401
from tests.test_production import GOOD


async def order_cod(client, variant_id, qty=2, **over):
    body = order_payload([{"variant_id": variant_id, "qty": qty}], payment_method="cod", **over)
    return await client.post("/api/orders", json=body)


async def the_order(session) -> Order:
    session.expire_all()
    return await session.scalar(select(Order))


async def stock_of(session, variant_id) -> int:
    session.expire_all()
    return await session.scalar(select(Variant.stock).where(Variant.id == variant_id))


async def set_status(admin_client, order_id, status):
    return await admin_client.post(f"/admin/order/edit/{order_id}", data={"status": status, "np_ttn": "", "manager_note": ""})


async def test_cod_order_reserves_stock(client, session, kite):
    vid = kite.variants[0].id
    r = await order_cod(client, vid)
    assert r.status_code == 201, r.text
    assert await stock_of(session, vid) == 1
    view = (await client.get(f"/api/orders/{r.json()['token']}")).json()
    assert (view["payment_method"], view["status"]) == ("cod", "new")
    assert (await order_cod(client, vid)).status_code == 409  # лишився один — двічі не продаємо
    assert await stock_of(session, vid) == 1


async def test_online_is_default_and_keeps_stock(client, session, kite):
    vid = kite.variants[0].id
    r = await client.post("/api/orders", json=order_payload([{"variant_id": vid, "qty": 2}]))
    assert (await client.get(f"/api/orders/{r.json()['token']}")).json()["payment_method"] == "online"
    assert await stock_of(session, vid) == 3


async def test_cod_can_be_switched_off(client, session, kite, monkeypatch):
    vid = kite.variants[0].id
    monkeypatch.setattr(settings, "cash_on_delivery", False)
    assert (await order_cod(client, vid)).status_code == 422
    assert await stock_of(session, vid) == 3


async def test_cod_order_is_not_paid_online(client, kite, monkeypatch):
    monkeypatch.setattr(settings, "mono_token", "t")
    token = (await order_cod(client, kite.variants[0].id)).json()["token"]
    r = await client.post(f"/api/orders/{token}/payment")
    assert r.status_code == 409 and "при отриманні" in r.json()["detail"]


@pytest.mark.parametrize(
    ("over", "expected"),
    [
        ({"payment_provider": "mono", "mono_token": ""}, {"online": False, "cod": True}),
        ({"payment_provider": "mono", "mono_token": "t"}, {"online": True, "cod": True}),
        ({"payment_provider": "liqpay", "liqpay_public_key": "p", "liqpay_private_key": ""}, {"online": False, "cod": True}),
        ({"payment_provider": "liqpay", "liqpay_public_key": "p", "liqpay_private_key": "k", "cash_on_delivery": False},
         {"online": True, "cod": False}),
    ],
)
async def test_available_methods(client, monkeypatch, over, expected):
    for key, value in over.items():
        monkeypatch.setattr(settings, key, value)
    assert (await client.get("/api/payments/methods")).json() == expected


async def test_not_cancelled_or_reminded_as_unpaid(client, session, kite, monkeypatch):
    monkeypatch.setattr(settings, "unpaid_order_days", 3)
    await order_cod(client, kite.variants[0].id)
    order = await the_order(session)
    order.created_at = datetime.now(UTC) - timedelta(days=4)
    await session.commit()
    assert await orders_to_remind(session) == []
    assert await cancel_stale_orders(session) == []


async def test_admin_flow_money_only_when_completed(admin_client, session, kite):
    vid = kite.variants[0].id
    await order_cod(admin_client, vid)
    order_id = (await the_order(session)).id
    await login(admin_client)

    for status in ("processing", "shipped"):
        assert (await set_status(admin_client, order_id, status)).status_code == 302
        assert (await the_order(session)).paid_at is None
        assert await stock_of(session, vid) == 1  # вдруге не списуємо
    await set_status(admin_client, order_id, "completed")
    assert (await the_order(session)).paid_at is not None
    assert await stock_of(session, vid) == 1


async def test_cancel_returns_stock_and_reopen_takes_again(admin_client, session, kite):
    vid = kite.variants[0].id
    await order_cod(admin_client, vid)
    order_id = (await the_order(session)).id
    await login(admin_client)
    await set_status(admin_client, order_id, "cancelled")
    assert await stock_of(session, vid) == 3
    await set_status(admin_client, order_id, "new")
    assert await stock_of(session, vid) == 1


async def test_import_keeps_reservation(client, session, kite):
    """У файлі Торгсофту зарезервовані штуки ще на складі: імпорт їх віднімає."""
    vid = kite.variants[0].id
    await order_cod(client, vid)
    await import_stock(session, parse([["Артикул", "Залишок"], ["K-1", "3"]]), apply=True)
    assert await stock_of(session, vid) == 1


async def test_manager_sees_what_to_do(admin_client, session, kite):
    await order_cod(admin_client, kite.variants[0].id)
    order = await session.scalar(select(Order))
    todo = {t.key: t.count for t in (await dashboard.collect(session)).todo}
    assert (todo["confirm"], todo["unpaid"]) == (1, 0)
    await login(admin_client)
    page = (await admin_client.get("/admin/order/list?status=new&payment=cod")).text
    assert order.number in page and "Нове, підтвердити" in page
    assert order.number not in (await admin_client.get("/admin/order/list?payment=online")).text


async def test_messages_do_not_ask_to_pay_online(client, session, kite):
    from sqlalchemy.orm import selectinload

    await order_cod(client, kite.variants[0].id)
    session.expire_all()
    order = await session.scalar(select(Order).options(selectinload(Order.items)))
    order.np_ttn = "20450012345678"
    telegram = notifications.new_order(order)
    assert "оплата при отриманні" in telegram and "очікує оплати" not in telegram
    created = mail.created_text(order)
    assert "при отриманні" in created and "Оплатити" not in created and "скасується" not in created
    for text in (mail.ready_text(order), mail.shipped_text(order)):
        assert "До сплати при отриманні: 4 798 грн" in text


def test_production_starts_without_bank_keys():
    assert production_problems(Settings(**(GOOD | {"mono_token": ""}))) == []
    half = {"mono_token": "", "payment_provider": "liqpay", "liqpay_public_key": "p", "liqpay_private_key": ""}
    assert any("LIQPAY" in p for p in production_problems(Settings(**(GOOD | half))))  # ключ вписали не весь




async def test_dashboard_page_shows_orders_to_confirm(admin_client, kite):
    await order_cod(admin_client, kite.variants[0].id)
    await login(admin_client)
    page = await admin_client.get("/admin/", follow_redirects=True)
    assert "Підтвердити по телефону" in page.text
    assert "/admin/orders?stage=confirm" in page.text
