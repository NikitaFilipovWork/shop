"""Оплата через monopay (інтернет-еквайринг monobank).

Сервер monobank підмінений (MockTransport). Підпис вебхуків — справжній ECDSA:
тест генерує пару ключів і віддає відкритий ключ так само, як /api/merchant/pubkey.
"""

import base64
import json
from decimal import Decimal

import httpx2
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

from app import monopay
from app.config import settings
from app.models import Order, Payment, Variant

D = Decimal
TOKEN = "test-mono-token"


def new_key():
    return ec.generate_private_key(ec.SECP256R1())


def pub_b64(key) -> str:
    pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return base64.b64encode(pem).decode()


def sign(key, body: bytes) -> str:
    return base64.b64encode(key.sign(body, ec.ECDSA(hashes.SHA256()))).decode()


class FakeMono:
    """Підмінений API monobank: запам'ятовує запити, видає рахунки й відкритий ключ."""

    def __init__(self):
        self.key = new_key()
        self.requests: list[httpx2.Request] = []
        self.invoices = 0
        self.statuses: dict[str, dict] = {}  # відповіді /invoice/status

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if request.headers.get("X-Token") != TOKEN:
            return httpx2.Response(403, json={"errCode": "FORBIDDEN"})
        if request.url.path == "/api/merchant/pubkey":
            return httpx2.Response(200, json={"key": pub_b64(self.key)})
        if request.url.path == "/api/merchant/invoice/create":
            self.invoices += 1
            inv = f"inv{self.invoices}"
            return httpx2.Response(
                200, json={"invoiceId": inv, "pageUrl": f"https://pay.mbnk.biz/{inv}"}
            )
        if request.url.path == "/api/merchant/invoice/status":
            body = self.statuses.get(request.url.params["invoiceId"])
            return httpx2.Response(200, json=body) if body else httpx2.Response(500)
        return httpx2.Response(404)

    def status_checks(self) -> int:
        return sum(r.url.path.endswith("/invoice/status") for r in self.requests)

    def created(self) -> list[dict]:
        return [
            json.loads(r.content)
            for r in self.requests
            if r.url.path.endswith("/invoice/create")
        ]


@pytest.fixture
def mono(monkeypatch):
    fake = FakeMono()
    monkeypatch.setattr(monopay, "transport", httpx2.MockTransport(fake))
    monkeypatch.setattr(monopay, "_pubkey_cache", None)
    monkeypatch.setattr(settings, "payment_provider", "mono")
    monkeypatch.setattr(settings, "mono_token", TOKEN)
    monkeypatch.setattr(settings, "site_url", "https://shop.example")
    monkeypatch.setattr(settings, "api_url", "https://api.shop.example")
    return fake


@pytest.fixture
async def order(client, make_product):
    product = await make_product(
        "Пенал Kite",
        slug="penal",
        variants=[
            {"sku": "P-1", "color": "Синій", "price": D("250"), "stock": 5},
            {"color": "Жовтий", "price": D("99.50"), "stock": 1},
        ],
    )
    blue, yellow = product.variants
    r = await client.post(
        "/api/orders",
        json={
            "customer": {
                "name": "Олена",
                "phone": "0671234567",
                "email": "olena@example.com",
            },
            "delivery": {"method": "pickup"},
            "items": [
                {"variant_id": blue.id, "qty": 2},
                {"variant_id": yellow.id, "qty": 1},
            ],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()  # total = 599.50


async def start(client, order) -> dict:
    r = await client.post(f"/api/orders/{order['token']}/payment")
    assert r.status_code == 200, r.text
    return r.json()


async def webhook(client, mono, body: dict, *, key=None, sign_with=None):
    raw = json.dumps(body).encode()
    headers = {
        "X-Sign": sign(sign_with or mono.key, raw),
        "Content-Type": "application/json",
    }
    return await client.post("/api/payments/mono/webhook", content=raw, headers=headers)


def event(
    invoice_id: str,
    status: str,
    *,
    amount=59950,
    modified="2026-12-22T10:00:00Z",
    **over,
) -> dict:
    body = {
        "invoiceId": invoice_id,
        "status": status,
        "amount": amount,
        "ccy": 980,
        "finalAmount": amount,
        "createdDate": "2026-12-22T09:59:00Z",
        "modifiedDate": modified,
    }
    body.update(over)
    return body


async def load(session, number) -> Order:
    session.expire_all()
    return await session.scalar(select(Order).where(Order.number == number))


async def stocks(session) -> list[int]:
    session.expire_all()
    return [
        v.stock for v in await session.scalars(select(Variant).order_by(Variant.id))
    ]


# ---------- створення рахунку ----------


async def test_start_payment_redirects_to_monopay(client, session, mono, order):
    pay = await start(client, order)

    assert pay == {"kind": "redirect", "url": "https://pay.mbnk.biz/inv1"}
    [body] = mono.created()
    assert body["amount"] == 59950  # копійки
    assert body["ccy"] == 980
    assert (
        body["redirectUrl"] == f"https://shop.example/order/{order['token']}?payment=1"
    )
    assert body["webHookUrl"] == "https://api.shop.example/api/payments/mono/webhook"
    info = body["merchantPaymInfo"]
    assert info["reference"].startswith(order["number"] + "-")
    assert info["destination"] == f"Оплата замовлення №{order['number']}"
    assert info["customerEmails"] == ["olena@example.com"]

    payment = await session.scalar(select(Payment))
    assert (payment.provider, payment.provider_invoice_id, payment.reference) == (
        "mono",
        "inv1",
        info["reference"],
    )
    assert payment.status == "created"


async def test_basket_for_fiscal_receipt(client, mono, order):
    """Склад кошика — для фіскального чека (ПРРО monobank вимагає merchantPaymInfo з товарами)."""
    await start(client, order)

    basket = mono.created()[0]["merchantPaymInfo"]["basketOrder"]

    assert basket == [
        {
            "name": "Пенал Kite (Синій)",
            "qty": 2,
            "sum": 25000,
            "total": 50000,
            "unit": "шт.",
            "code": "P-1",
        },
        {
            "name": "Пенал Kite (Жовтий)",
            "qty": 1,
            "sum": 9950,
            "total": 9950,
            "unit": "шт.",
            "code": basket[1]["code"],
        },
    ]
    assert basket[1]["code"]  # без артикула — код варіанта
    assert sum(i["total"] for i in basket) == 59950


async def test_no_token_means_payments_disabled(client, mono, order, monkeypatch):
    monkeypatch.setattr(settings, "mono_token", "")

    r = await client.post(f"/api/orders/{order['token']}/payment")

    assert r.status_code == 503


async def test_monobank_down(client, mono, order, monkeypatch):
    monkeypatch.setattr(
        monopay, "transport", httpx2.MockTransport(lambda r: httpx2.Response(500))
    )

    r = await client.post(f"/api/orders/{order['token']}/payment")

    assert r.status_code == 502


# ---------- вебхук ----------


async def test_success_marks_paid_and_writes_off_stock(client, session, mono, order):
    await start(client, order)

    r = await webhook(client, mono, event("inv1", "success"))

    assert r.status_code == 200, r.text
    o = await load(session, order["number"])
    assert o.status == "paid" and o.paid_at is not None
    assert await stocks(session) == [3, 0]
    payment = await session.scalar(select(Payment))
    assert payment.status == "success"


async def test_bad_signature_rejected(client, session, mono, order):
    await start(client, order)

    r = await webhook(client, mono, event("inv1", "success"), sign_with=new_key())

    assert r.status_code == 400
    assert (await load(session, order["number"])).status == "new"


async def test_missing_signature_rejected(client, mono, order):
    await start(client, order)
    r = await client.post(
        "/api/payments/mono/webhook",
        content=json.dumps(event("inv1", "success")).encode(),
    )
    assert r.status_code == 400


async def test_monobank_rotated_key(client, session, mono, order):
    """monobank змінив ключ: перший раз перевірка не пройде зі старим — перезавантажуємо ключ."""
    await start(client, order)
    await webhook(client, mono, event("inv1", "processing"))  # ключ закешовано
    mono.key = new_key()

    r = await webhook(
        client, mono, event("inv1", "success", modified="2026-12-22T10:01:00Z")
    )

    assert r.status_code == 200
    assert (await load(session, order["number"])).status == "paid"


async def test_out_of_order_webhooks(client, session, mono, order):
    """Вебхуки можуть прийти не по порядку: старіший «processing» не скасовує «success»."""
    await start(client, order)
    await webhook(
        client, mono, event("inv1", "success", modified="2026-12-22T10:05:00Z")
    )

    await webhook(
        client, mono, event("inv1", "processing", modified="2026-12-22T10:01:00Z")
    )

    payment = await session.scalar(select(Payment))
    assert payment.status == "success"
    assert await stocks(session) == [3, 0]


async def test_repeated_success_is_idempotent(client, session, mono, order):
    await start(client, order)
    for _ in range(3):
        assert (
            await webhook(client, mono, event("inv1", "success"))
        ).status_code == 200

    assert await stocks(session) == [3, 0]


async def test_wrong_amount_not_paid(client, session, mono, order):
    await start(client, order)

    await webhook(client, mono, event("inv1", "success", amount=100))

    assert (await load(session, order["number"])).status == "new"
    payment = await session.scalar(select(Payment))
    assert "Сума" in payment.error


@pytest.mark.parametrize("status", ["failure", "expired"])
async def test_failed_payment_allows_retry(client, session, mono, order, status):
    await start(client, order)

    await webhook(
        client, mono, event("inv1", status, failureReason="Недостатньо коштів")
    )

    assert (await load(session, order["number"])).status == "new"
    body = (await client.get(f"/api/orders/{order['token']}")).json()
    assert body["payment_status"] == status
    assert (await start(client, order))["url"].endswith("inv2")


async def test_unknown_invoice_ignored(client, mono, order):
    r = await webhook(client, mono, event("nope", "success"))
    assert r.status_code == 200


async def test_liqpay_still_available_as_option(client, order, monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "liqpay")
    monkeypatch.setattr(settings, "liqpay_public_key", "pub")
    monkeypatch.setattr(settings, "liqpay_private_key", "priv")

    pay = await start(client, order)

    assert pay["kind"] == "form"
    assert pay["action"] == "https://www.liqpay.ua/api/3/checkout"


async def test_garbage_body_rejected(client, mono):
    raw = b"[1, 2]"
    r = await client.post("/api/payments/mono/webhook", content=raw, headers={"X-Sign": sign(mono.key, raw)})
    assert r.status_code == 400
