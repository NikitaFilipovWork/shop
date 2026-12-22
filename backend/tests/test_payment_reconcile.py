"""Вебхук може загубитися (сервер перезапускався, збій мережі): гроші списано, а замовлення «неоплачене».
Тому сайт сам питає monobank про відкриті рахунки. І не дає оплатити те, чого вже немає на складі."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import housekeeping, telegram as tg
from app.config import settings
from app.models import Order, Payment, Product, Variant
from tests.test_monopay import event, load, mono, order, start, stocks, webhook  # noqa: F401


@pytest.fixture
def sent(monkeypatch) -> list[str]:
    texts: list[str] = []

    async def notify(text: str) -> bool:
        texts.append(text)
        return True

    monkeypatch.setattr(tg, "notify", notify)
    return texts


def maker(session):
    return async_sessionmaker(session.bind, expire_on_commit=False)


async def age(session, model, **delta):
    session.expire_all()
    for row in await session.scalars(select(model)):
        row.created_at = datetime.now(UTC) - timedelta(**delta)
    await session.commit()


# ---------- загублений вебхук ----------


async def test_lost_webhook_is_recovered(client, session, mono, order, sent):
    await start(client, order)
    mono.statuses["inv1"] = event("inv1", "success")

    await housekeeping.run_once(maker(session))

    assert (await load(session, order["number"])).status == "paid"
    assert await stocks(session) == [3, 0]
    assert "Оплачено замовлення" in sent[-1]  # менеджер дізнається так само, як від вебхука

    count = len(sent)
    await webhook(client, mono, event("inv1", "success"))  # запізнілий вебхук нічого не подвоює
    await housekeeping.run_once(maker(session))
    assert await stocks(session) == [3, 0]
    assert len(sent) == count


async def test_expired_invoice_is_noticed(client, session, mono, order):
    """monobank не надсилає вебхук про прострочений рахунок."""
    await start(client, order)
    mono.statuses["inv1"] = event("inv1", "expired")
    await housekeeping.run_once(maker(session))
    assert (await session.scalar(select(Payment.status))) == "expired"

    checks = mono.status_checks()
    await housekeeping.run_once(maker(session))
    assert mono.status_checks() == checks  # закриті рахунки більше не перевіряємо


async def test_bank_down_does_not_break_anything(client, session, mono, order):
    await start(client, order)
    await housekeeping.run_once(maker(session))  # monobank відповідає 500
    assert (await load(session, order["number"])).status == "new"


async def test_paid_order_is_not_auto_cancelled(client, session, mono, order, monkeypatch):
    """Спершу звіряємо оплати, і лише потім скасовуємо неоплачене."""
    monkeypatch.setattr(settings, "unpaid_order_days", 3)
    await start(client, order)
    await age(session, Order, days=4)
    mono.statuses["inv1"] = event("inv1", "success")

    await housekeeping.run_once(maker(session))

    assert (await load(session, order["number"])).status == "paid"


async def test_order_with_open_invoice_is_not_cancelled_yet(client, session, mono, order, monkeypatch):
    """Покупець саме зараз на сторінці банку — не скасовуємо замовлення під ним."""
    monkeypatch.setattr(settings, "unpaid_order_days", 3)
    await start(client, order)
    await age(session, Order, days=4)
    mono.statuses["inv1"] = event("inv1", "processing")

    await housekeeping.run_once(maker(session))
    assert (await load(session, order["number"])).status == "new"

    mono.statuses["inv1"] = event("inv1", "expired", modified="2026-12-22T12:00:00Z")
    await housekeeping.run_once(maker(session))
    assert (await load(session, order["number"])).status == "cancelled"


async def test_order_page_asks_bank_when_buyer_waits(client, session, mono, order, sent):
    """Покупець повернувся з банку, а вебхука нема: сторінка просить перевірити (?check=1)."""
    await start(client, order)
    mono.statuses["inv1"] = event("inv1", "success")
    url = f"/api/orders/{order['token']}"

    assert (await client.get(url)).json()["status"] == "new"
    assert mono.status_checks() == 0  # звичайний перегляд банк не турбує

    assert (await client.get(url, params={"check": 1})).json()["status"] == "paid"
    assert "Оплачено замовлення" in sent[-1]


async def test_bank_is_not_asked_too_often(client, mono, order):
    await start(client, order)
    mono.statuses["inv1"] = event("inv1", "created")
    for _ in range(5):
        await client.get(f"/api/orders/{order['token']}", params={"check": 1})
    assert mono.status_checks() == 1


async def test_webhook_during_check_is_not_counted_twice(client, session, mono, order, monkeypatch):
    """Поки сторінка питає банк, приходить вебхук: товар списуємо один раз."""
    from app import monopay

    await start(client, order)
    mono.statuses["inv1"] = event("inv1", "success")
    real = monopay.invoice_status

    async def slow(invoice_id, timeout=15):
        body = await real(invoice_id, timeout)
        await webhook(client, mono, event("inv1", "success"))
        return body

    monkeypatch.setattr(monopay, "invoice_status", slow)
    r = await client.get(f"/api/orders/{order['token']}", params={"check": 1})

    assert r.json()["status"] == "paid"
    assert await stocks(session) == [3, 0]


# ---------- один рахунок на замовлення ----------


async def test_second_click_opens_same_invoice(client, session, mono, order):
    """Два кліки чи дві вкладки — той самий рахунок: двічі не заплатять."""
    first = await start(client, order)
    second = await start(client, order)
    assert first == second
    assert mono.invoices == 1


async def test_old_invoice_is_replaced(client, session, mono, order):
    await start(client, order)
    await age(session, Payment, hours=2)
    assert (await start(client, order))["url"].endswith("inv2")


# ---------- наявність перед оплатою ----------


async def test_cannot_pay_for_sold_out_item(client, session, mono, order):
    yellow = (await session.scalars(select(Variant).order_by(Variant.id))).all()[1]
    yellow.stock = 0
    await session.commit()

    r = await client.post(f"/api/orders/{order['token']}/payment")

    assert r.status_code == 409
    [problem] = r.json()["detail"]["items"]
    assert problem == {"label": "Пенал Kite (Жовтий)", "requested": 1, "available": 0}
    assert mono.invoices == 0


async def test_cannot_pay_for_hidden_product(client, session, mono, order):
    (await session.scalar(select(Product))).is_published = False
    await session.commit()
    r = await client.post(f"/api/orders/{order['token']}/payment")
    assert r.status_code == 409
    assert len(r.json()["detail"]["items"]) == 2
