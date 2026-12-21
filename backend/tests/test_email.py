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
