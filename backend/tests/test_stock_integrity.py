"""Залишок сходиться за будь-якого шляху замовлення: нестача, скасування, ручна оплата, застаріла форма."""

import pytest
from sqlalchemy import select

from app import liqpay, telegram as tg
from app.models import Variant
from tests.test_admin import admin_client, login  # noqa: F401
from tests.test_payments import (  # noqa: F401
    callback_body,
    liqpay_keys,
    load_order,
    order,
    paid_params,
    start_payment,
    stocks,
)


@pytest.fixture
def telegram(monkeypatch) -> list[str]:
    """Тексти сповіщень менеджеру."""
    sent: list[str] = []

    async def notify(text: str) -> bool:
        sent.append(text)
        return True

    monkeypatch.setattr(tg, "notify", notify)
    return sent


async def pay(client, order, **over):
    form = await start_payment(client, order)
    ref = liqpay.decode(form["data"])["order_id"]
    r = await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(ref, **over)))
    assert r.status_code == 200
    return ref


async def sold_in_shop(session, index: int, left: int):
    v = (await session.scalars(select(Variant).order_by(Variant.id))).all()[index]
    v.stock = left
    await session.commit()


async def edit(admin_client, order_id, **data):
    return await admin_client.post(f"/admin/order/edit/{order_id}", data={"manager_note": "", **data})


async def test_cancel_returns_only_what_was_taken(admin_client, client, session, order):
    """Синіх лишилось 1, а оплатили 2: списали 1 — при скасуванні й повертаємо 1, а не 2."""
    form = await start_payment(client, order)
    await sold_in_shop(session, 0, 1)
    ref = liqpay.decode(form["data"])["order_id"]
    await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(ref)))
    assert await stocks(session) == [0, 0]

    order_id = (await load_order(session, order["number"])).id
    await login(admin_client)
    await edit(admin_client, order_id, status="cancelled")

    assert await stocks(session) == [1, 1]


async def test_manager_is_told_about_shortage(client, session, order, telegram):
    form = await start_payment(client, order)
    await sold_in_shop(session, 0, 1)
    ref = liqpay.decode(form["data"])["order_id"]
    await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(ref)))

    text = telegram[-1]
    assert "Не вистачає на складі" in text
    assert "Пенал (Синій)" in text and "1 шт" in text
    assert "Не вистачає на складі" in (await load_order(session, order["number"])).manager_note


async def test_no_shortage_no_warning(client, session, order, telegram):
    await pay(client, order)
    assert "Не вистачає" not in telegram[-1]
    assert (await load_order(session, order["number"])).manager_note == ""


async def test_marked_paid_by_hand_takes_stock(admin_client, client, session, order):
    """Покупець заплатив готівкою на касі: менеджер сам ставить «Оплачено» — товар теж списується."""
    order_id = (await load_order(session, order["number"])).id
    await login(admin_client)

    r = await edit(admin_client, order_id, status="processing")
    assert r.status_code in (302, 303), r.text

    assert await stocks(session) == [3, 0]
    o = await load_order(session, order["number"])
    assert o.paid_at is not None
    assert "вручну" in o.manager_note

    await edit(admin_client, order_id, status="shipped")
    assert await stocks(session) == [3, 0]  # далі статуси залишок не чіпають


async def test_stale_form_cannot_undo_payment(admin_client, client, session, order):
    """Менеджер відкрив форму, поки замовлення було новим; покупець оплатив; менеджер зберіг нотатку."""
    await pay(client, order)
    order_id = (await load_order(session, order["number"])).id
    await login(admin_client)

    r = await edit(admin_client, order_id, status="new", manager_note="подзвонити")

    assert r.status_code == 400
    assert "вже оплачено" in r.text
    assert (await load_order(session, order["number"])).status == "paid"


async def test_refund_in_bank_notifies_manager(client, session, order, telegram):
    form = await start_payment(client, order)
    ref = liqpay.decode(form["data"])["order_id"]
    await client.post("/api/payments/liqpay/callback", data=callback_body(paid_params(ref)))
    sent = len(telegram)

    body = callback_body(paid_params(ref, status="reversed"))
    await client.post("/api/payments/liqpay/callback", data=body)
    await client.post("/api/payments/liqpay/callback", data=body)

    assert len(telegram) == sent + 1  # одне сповіщення, не два
    assert "повернуто" in telegram[-1]
    assert (await load_order(session, order["number"])).status == "paid"  # рішення — за менеджером
