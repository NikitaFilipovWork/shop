"""Сповіщення менеджеру в Telegram.

Сервер Telegram підмінений (MockTransport), тести не ходять в інтернет.
"""

import json
from decimal import Decimal

import httpx2
import pytest

from app import liqpay, telegram
from app.config import settings

D = Decimal


# ---------- клієнт ----------


def tg_server(status=200):
    seen = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(status, json={"ok": status == 200})

    return httpx2.MockTransport(respond), seen


@pytest.fixture
def tg_keys(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "123:ABC")
    monkeypatch.setattr(settings, "telegram_chat_id", "-100500")


async def test_notify_sends_message(tg_keys, monkeypatch):
    transport, seen = tg_server()
    monkeypatch.setattr(telegram, "transport", transport)

    assert await telegram.notify("<b>Нове замовлення</b>") is True

    [req] = seen
    assert str(req.url) == "https://api.telegram.org/bot123:ABC/sendMessage"
    body = json.loads(req.content)
    assert body["chat_id"] == "-100500"
    assert body["text"] == "<b>Нове замовлення</b>"
    assert body["parse_mode"] == "HTML"
    assert body["disable_web_page_preview"] is True


async def test_notify_disabled_without_token(monkeypatch):
    transport, seen = tg_server()
    monkeypatch.setattr(telegram, "transport", transport)
    monkeypatch.setattr(settings, "telegram_bot_token", "")

    assert await telegram.notify("x") is False
    assert seen == []


async def test_notify_never_raises(tg_keys, monkeypatch):
    """Telegram недоступний — замовлення все одно має оформитися."""
    transport, _ = tg_server(status=500)
    monkeypatch.setattr(telegram, "transport", transport)
    assert await telegram.notify("x") is False

    def boom(request):
        raise httpx2.ConnectError("no network")

    monkeypatch.setattr(telegram, "transport", httpx2.MockTransport(boom))
    assert await telegram.notify("x") is False


# ---------- коли й що надсилаємо ----------


@pytest.fixture
def sent(monkeypatch):
    messages: list[str] = []

    async def fake_notify(text: str) -> bool:
        messages.append(text)
        return True

    monkeypatch.setattr(telegram, "notify", fake_notify)
    monkeypatch.setattr(settings, "api_url", "https://api.shop.example")
    return messages


@pytest.fixture
async def product(make_product):
    return await make_product(
        "Пенал <Kite> & Co",
        slug="penal",
        variants=[{"color": "Синій", "price": D("250"), "stock": 5}],
    )


async def create_order(client, product, **over):
    body = {
        "customer": {"name": "Олена Петренко", "phone": "0671234567"},
        "delivery": {
            "method": "nova_poshta",
            "city_ref": "c",
            "city_name": "Київ",
            "warehouse_ref": "w",
            "warehouse_name": "Відділення №1",
        },
        "comment": "Подзвоніть після 18:00",
        "items": [{"variant_id": product.variants[0].id, "qty": 2}],
    }
    body.update(over)
    r = await client.post("/api/orders", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def test_new_order_notification(client, sent, product):
    order = await create_order(client, product)

    [text] = sent
    assert f"Нове замовлення №{order['number']}" in text
    assert "Олена Петренко" in text
    assert "+380671234567" in text
    assert "Пенал &lt;Kite&gt; &amp; Co (Синій) × 2" in text  # HTML екранується
    assert "500 грн" in text
    assert "Нова Пошта: Київ, Відділення №1" in text
    assert "Подзвоніть після 18:00" in text
    assert "очікує оплати" in text
    assert "https://api.shop.example/admin/order/details/" in text


async def test_pickup_order_notification(client, sent, product):
    await create_order(client, product, delivery={"method": "pickup"}, comment="")

    [text] = sent
    assert "Самовивіз" in text
    assert "Коментар" not in text


async def test_failed_order_sends_nothing(client, sent, product):
    r = await client.post(
        "/api/orders",
        json={
            "customer": {"name": "Олена", "phone": "0671234567"},
            "delivery": {"method": "pickup"},
            "items": [{"variant_id": product.variants[0].id, "qty": 50}],
        },
    )
    assert r.status_code in (409, 422)
    assert sent == []


@pytest.fixture
def liqpay_keys(monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "liqpay")
    monkeypatch.setattr(settings, "liqpay_public_key", "pub")
    monkeypatch.setattr(settings, "liqpay_private_key", "priv")
    monkeypatch.setattr(settings, "liqpay_sandbox", True)


async def pay(client, order, status="sandbox", amount=500.0, reference=None):
    if reference is None:
        form = (await client.post(f"/api/orders/{order['token']}/payment")).json()
        reference = liqpay.decode(form["data"])["order_id"]
    data = liqpay.encode(
        {"status": status, "order_id": reference, "amount": amount, "currency": "UAH", "payment_id": 1}
    )
    r = await client.post("/api/payments/liqpay/callback", data={"data": data, "signature": liqpay.sign(data, "priv")})
    assert r.status_code == 200
    return reference


async def test_paid_notification_once(client, sent, product, liqpay_keys):
    order = await create_order(client, product)
    sent.clear()

    oid = await pay(client, order)
    await pay(client, order, reference=oid)  # LiqPay повторив callback

    [text] = sent
    assert f"Оплачено замовлення №{order['number']}" in text
    assert "500 грн" in text
    assert "тестовий режим" in text


async def test_failed_payment_is_quiet(client, sent, product, liqpay_keys):
    order = await create_order(client, product)
    sent.clear()

    await pay(client, order, status="failure")

    assert sent == []


async def test_payment_problem_alert(client, sent, product, liqpay_keys):
    order = await create_order(client, product)
    # Покупець відкрив оплату у двох вкладках і заплатив в обох.
    forms = [(await client.post(f"/api/orders/{order['token']}/payment")).json() for _ in range(2)]
    first, second = (liqpay.decode(f["data"])["order_id"] for f in forms)
    await pay(client, order, reference=first)
    sent.clear()

    await pay(client, order, reference=second)

    [text] = sent
    assert "⚠️" in text
    assert f"№{order['number']}" in text
    assert "повернути кошти" in text
