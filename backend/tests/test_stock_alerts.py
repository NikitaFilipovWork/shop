"""«Повідомити, коли з'явиться»: один лист, коли товар знову в наявності."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from app import ratelimit
from app.config import settings
from app.models import StockAlert, Variant
from tests.test_admin import admin_client, login  # noqa: F401
from tests.test_email import noon, outbox, remind  # noqa: F401
from tests.test_monopay import mono  # noqa: F401

D = Decimal


@pytest.fixture
async def gone(make_product, monkeypatch):
    monkeypatch.setattr(settings, "site_url", "https://shop.example")
    p = await make_product("Рюкзак Kite", slug="kite", variants=[{"color": "Синій", "price": D("100"), "stock": 0}])
    return p.variants[0]


async def ask(client, variant_id, email="olena@example.com"):
    return await client.post(f"/api/variants/{variant_id}/notify", json={"email": email})


async def waiting(session) -> list[str]:
    return list(await session.scalars(select(StockAlert.email).order_by(StockAlert.id)))


async def test_one_email_when_back_in_stock(client, session, gone, outbox, noon):
    variant_id = gone.id
    assert (await ask(client, variant_id)).status_code == 204
    assert (await ask(client, variant_id, "OLENA@example.com")).status_code == 204  # двічі натиснули
    assert await waiting(session) == ["olena@example.com"]

    await remind(session)
    assert outbox == []  # ще немає в наявності

    (await session.get(Variant, variant_id)).stock = 3
    await session.commit()
    await remind(session)
    await remind(session)

    [msg] = outbox
    assert msg["To"] == "olena@example.com"
    assert "знову в наявності" in msg["Subject"]
    assert f"https://shop.example/product/kite?variant={variant_id}" in msg.get_content()
    assert await waiting(session) == []  # адресу більше не зберігаємо


async def test_waits_for_morning_and_for_smtp(client, session, gone, outbox, noon, monkeypatch):
    await ask(client, gone.id)
    gone.stock = 1
    await session.commit()
    noon["now"] = noon["now"].replace(hour=2)
    await remind(session)
    assert outbox == [] and len(await waiting(session)) == 1


async def test_hidden_product_is_not_announced(client, session, gone, outbox, noon):
    await ask(client, gone.id)
    gone.stock = 1
    gone.product.is_published = False
    await session.commit()
    await remind(session)
    assert outbox == []


async def test_bad_requests(client, session, gone, make_product, outbox, monkeypatch):
    hidden = await make_product("Прихований", slug="h", is_published=False)
    assert (await ask(client, 999)).status_code == 404
    assert (await ask(client, hidden.variants[0].id)).status_code == 404
    assert (await ask(client, gone.id, "не пошта")).status_code == 422
    monkeypatch.setattr(ratelimit.stock_alerts, "limit", 0)
    assert (await ask(client, gone.id)).status_code == 429
    assert await waiting(session) == []


async def test_offered_only_when_mail_works(client, gone, outbox, monkeypatch):
    """Не обіцяємо листа, якщо пошту не налаштовано."""
    assert (await client.get("/api/products/kite")).json()["notify_available"] is True
    monkeypatch.setattr(settings, "smtp_host", "")
    assert (await client.get("/api/products/kite")).json()["notify_available"] is False
    assert (await ask(client, gone.id)).status_code == 503


async def test_manager_sees_demand(admin_client, session, gone, outbox):
    for email in ("a@example.com", "b@example.com"):
        await ask(admin_client, gone.id, email)
    await login(admin_client)
    home = (await admin_client.get("/admin/")).text
    assert "Покупці чекають" in home and "Рюкзак Kite" in home
    assert "a@example.com" in (await admin_client.get("/admin/stock-alert/list")).text
