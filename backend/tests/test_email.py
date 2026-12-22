"""Листи покупцю, як у великих магазинах: «оплату отримано» і «відправлено, ось ТТН».

Працює, лише якщо власник вписав пошту для відправки (SMTP_HOST тощо). Без email покупця — мовчимо.
"""

import pytest

from app import mail, notifications
from app.config import settings
from tests.test_admin import admin_client, login  # noqa: F401
from tests.test_monopay import event, mono, order, start, webhook  # noqa: F401


@pytest.fixture
def outbox(monkeypatch):
    sent: list = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from", "Ранець <shop@example.com>")
    monkeypatch.setattr(mail, "deliver", lambda msg: sent.append(msg))
    return sent


async def test_paid_email_to_customer(client, mono, order, outbox):
    outbox.clear()  # лист «замовлення прийнято»
    await start(client, order)
    await webhook(client, mono, event("inv1", "success"))

    [msg] = outbox
    assert msg["To"] == "olena@example.com"
    assert f"№{order['number']}" in msg["Subject"]
    body = msg.get_content()
    assert "оплату отримано" in body.lower()
    assert f"https://shop.example/order/{order['token']}" in body
    assert "599,50 грн" in body


async def test_no_smtp_no_email(client, mono, order, monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(mail, "deliver", lambda msg: sent.append(msg))
    await start(client, order)
    await webhook(client, mono, event("inv1", "success"))
    assert sent == []


async def test_shipped_email_with_tracking(admin_client, session, make_product, outbox, monkeypatch):
    from tests.test_admin_workflow import paid_order

    monkeypatch.setattr(settings, "site_url", "https://shop.example")
    p = await make_product("Термос", slug="t")
    o = await paid_order(session, p.variants[0], 1)
    o.customer_email = "olena@example.com"
    await session.commit()
    order_id = o.id
    await login(admin_client)

    await admin_client.post(f"/admin/order/edit/{order_id}", data={"status": "shipped", "np_ttn": "20450012345678"})
    await admin_client.post(f"/admin/order/edit/{order_id}", data={"status": "shipped", "np_ttn": "20450012345678", "manager_note": "x"})

    [msg] = outbox  # вдруге (статус не змінився) не надсилаємо
    body = msg.get_content()
    assert "20450012345678" in body
    assert "https://novaposhta.ua/tracking/?cargo_number=20450012345678" in body
    assert "https://shop.example/order/tok" in body


def test_mail_failure_is_swallowed(monkeypatch):
    """Збій пошти не повинен ламати оплату чи збереження замовлення."""
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")

    def boom(msg):
        raise OSError("smtp down")

    monkeypatch.setattr(mail, "deliver", boom)
    assert mail.send("a@example.com", "Тема", "Текст") is False


def test_test_mode_label_only_for_liqpay(monkeypatch):
    from decimal import Decimal

    from app.models import Order

    o = Order(number="1", customer_name="О", customer_phone="+380", delivery_method="pickup", total=Decimal("1"))
    monkeypatch.setattr(settings, "liqpay_sandbox", True)
    monkeypatch.setattr(settings, "payment_provider", "mono")
    assert "тестовий" not in notifications.order_paid(o)
    monkeypatch.setattr(settings, "payment_provider", "liqpay")
    assert "тестовий" in notifications.order_paid(o)


# ---------- замовлення прийнято, нагадування, видача, скасування ----------


async def test_created_email_has_link_to_pay(client, mono, outbox, make_product):
    """Покупець закрив вкладку, не заплативши: посилання на замовлення є в пошті."""
    from tests.test_orders import order_payload

    p = await make_product("Пенал", slug="p")
    payload = order_payload([{"variant_id": p.variants[0].id, "qty": 1}])
    payload["customer"]["email"] = "olena@example.com"
    created = (await client.post("/api/orders", json=payload)).json()

    [msg] = outbox
    assert "прийнято" in msg["Subject"]
    body = msg.get_content()
    assert f"https://shop.example/order/{created['token']}" in body
    assert "Пенал" in body and "3 дн" in body


@pytest.fixture
def noon(monkeypatch):
    from datetime import datetime

    from app import housekeeping

    clock = {"now": datetime(2026, 12, 22, 12, 0, tzinfo=housekeeping.KYIV)}
    monkeypatch.setattr(housekeeping, "kyiv_now", lambda: clock["now"])
    return clock


async def unpaid(session, number, hours, email="olena@example.com", **kw):
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from app.models import Order

    fields = dict(number=number, token=number, status="new", customer_name="Олена", customer_phone="+380671234567",
                  customer_email=email, delivery_method="pickup", total=Decimal("100"),
                  created_at=datetime.now(UTC) - timedelta(hours=hours)) | kw
    session.add(Order(**fields))
    await session.commit()


async def remind(session):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app import housekeeping

    await housekeeping.run_once(async_sessionmaker(session.bind, expire_on_commit=False))


async def test_one_reminder_about_unpaid_order(session, outbox, noon, mono):
    await unpaid(session, "1", hours=24)
    await unpaid(session, "2", hours=3)  # ще рано
    await unpaid(session, "3", hours=24, email=None)
    await unpaid(session, "4", hours=24, status="cancelled")

    await remind(session)
    await remind(session)

    [msg] = outbox
    assert "чекає на оплату" in msg["Subject"]
    assert "https://shop.example/order/1" in msg.get_content()


async def test_no_reminders_at_night(session, outbox, noon):
    noon["now"] = noon["now"].replace(hour=3)
    await unpaid(session, "1", hours=24)
    await remind(session)
    assert outbox == []


async def test_customer_is_told_about_auto_cancel(session, outbox, noon):
    await unpaid(session, "1", hours=24 * 4)
    await remind(session)
    [msg] = outbox
    assert "скасовано" in msg["Subject"]


async def test_pickup_order_ready_email(admin_client, session, outbox):
    from sqlalchemy import select

    from app.models import Order

    await unpaid(session, "77", hours=1)
    order_id = await session.scalar(select(Order.id))
    await login(admin_client)

    page = await admin_client.get(f"/admin/order/edit/{order_id}")
    assert "готове до видачі" in page.text
    await admin_client.post(f"/admin/order/edit/{order_id}", data={"status": "shipped"})

    [msg] = outbox
    assert "можна забрати" in msg["Subject"]
    assert "Готове до видачі" in (await admin_client.get("/admin/order/list")).text


async def test_manager_cancel_email(admin_client, session, outbox, make_product):
    from tests.test_admin_workflow import paid_order

    o = await paid_order(session, (await make_product("Т", slug="t")).variants[0], 1)
    o.customer_email = "olena@example.com"
    await session.commit()
    await login(admin_client)
    await admin_client.post(f"/admin/order/edit/{o.id}", data={"status": "cancelled"})
    [msg] = outbox
    assert "скасовано" in msg["Subject"]
    assert "повернення коштів" in msg.get_content()


async def test_tracking_added_after_status_still_sends_email(admin_client, session, outbox, make_product):
    """Спершу поставили «Відправлено», а ТТН вписали згодом: лист іде, коли є що відстежувати."""
    from tests.test_admin_workflow import paid_order

    o = await paid_order(session, (await make_product("Т", slug="t")).variants[0], 1)
    o.customer_email = "olena@example.com"
    await session.commit()
    url = f"/admin/order/edit/{o.id}"
    await login(admin_client)
    await admin_client.post(url, data={"status": "shipped"})
    assert outbox == []
    await admin_client.post(url, data={"status": "shipped", "np_ttn": "20450012345678"})
    await admin_client.post(url, data={"status": "completed", "np_ttn": "20450012345678"})
    [msg] = outbox
    assert "20450012345678" in msg.get_content()


def test_line_break_in_product_name_does_not_lose_email(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(mail, "deliver", lambda msg: sent.append(msg))
    assert mail.send("a@example.com", "Рюкзак\nKite: в наявності", "Текст") is True
    assert sent[0]["Subject"] == "Рюкзак Kite: в наявності"
    assert mail.send("a@example.com\nBcc: x@example.com", "Тема", "Текст") is False
