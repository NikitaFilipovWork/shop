"""Головна сторінка адмінки: продажі, що зробити сьогодні, що закінчується, що ще не налаштовано."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app import dashboard
from app.config import settings
from app.models import Order, OrderItem, Payment
from tests.test_admin import admin_client, login  # noqa: F401

D = Decimal
NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)  # 12:00 у Києві


@pytest.fixture
def add_order(session):
    counter = iter(range(1, 100))

    async def add(status="paid", total="100", paid_ago=timedelta(hours=1), variant=None, qty=1, **kw):
        number = str(10000 + next(counter))
        order = Order(
            number=number, token=number, status=status, customer_name="О", customer_phone="+380671234567",
            total=D(total), paid_at=NOW - paid_ago if paid_ago is not None else None,
            **{"delivery_method": "pickup"} | kw,
        )
        if variant is not None:
            order.items.append(OrderItem(variant_id=variant.id, product_name="Т", price=D(total), qty=qty, taken=qty))
        session.add(order)
        await session.commit()
        return order

    return add


async def test_sales_by_period_in_kyiv_time(session, add_order):
    await add_order(total="100", paid_ago=timedelta(hours=1))
    # 23:30 учора за Києвом — ще не «сьогодні», хоча за UTC минуло лише 12,5 години
    await add_order(total="200", paid_ago=timedelta(hours=12, minutes=30))
    await add_order(total="400", paid_ago=timedelta(days=20))
    await add_order(total="800", paid_ago=timedelta(days=40))
    await add_order(status="cancelled", total="1600")
    await add_order(status="new", total="3200", paid_ago=None)

    day, week, month = (await dashboard.collect(session, now=NOW)).sales
    assert (day.label, day.total, day.orders) == ("Сьогодні", D("100"), 1)
    assert (week.total, week.orders) == (D("300"), 2)
    assert (month.total, month.orders, month.average) == (D("700"), 3, D("700") / 3)


async def test_no_sales_is_zero_not_error(session):
    day = (await dashboard.collect(session, now=NOW)).sales[0]
    assert (day.total, day.orders, day.average) == (0, 0, 0)


async def test_todo_counts(session, add_order, make_product):
    await add_order(status="paid", in_torgsoft=True)
    await add_order(status="processing", in_torgsoft=True)
    await add_order(status="new", paid_ago=None)
    await add_order(status="shipped", delivery_method="nova_poshta", in_torgsoft=True)
    await add_order(status="shipped", delivery_method="nova_poshta", np_ttn="20450012345678")
    order = await add_order(status="cancelled")
    session.add(Payment(order_id=order.id, reference="r1", amount=D("1"), status="success", error="Оплачено скасоване замовлення"))
    await make_product("Без фото", slug="nophoto")
    await make_product("Прихований, є на складі", slug="hidden", is_published=False)
    await make_product("Прихований, немає", slug="hidden0", is_published=False, variants=[{"price": D("1"), "stock": 0}])
    await session.commit()

    todo = {t.key: t.count for t in (await dashboard.collect(session, now=NOW)).todo}
    assert todo == {
        "paid": 1, "processing": 1, "no_ttn": 1, "refund": 1, "confirm": 0, "torgsoft": 1, "unpaid": 1, "no_photo": 1, "hidden": 1,
    }


async def test_restock_lists_what_sells_and_runs_out(session, add_order, make_product):
    hit = (await make_product("Хіт", slug="hit", variants=[{"price": D("1"), "stock": 2}])).variants[0]
    slow = (await make_product("Не купують", slug="slow", variants=[{"price": D("1"), "stock": 1}])).variants[0]  # noqa: F841
    plenty = (await make_product("Багато", slug="plenty", variants=[{"price": D("1"), "stock": 50}])).variants[0]
    await add_order(variant=hit, qty=6)
    await add_order(variant=plenty, qty=9)

    data = await dashboard.collect(session, now=NOW)
    assert [(r.name, r.sold, r.stock) for r in data.restock] == [("Хіт", 6, 2)]
    assert [(r.name, r.sold) for r in data.top] == [("Багато", 9), ("Хіт", 6)]


def test_setup_checklist_never_shows_secrets(monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "mono")
    monkeypatch.setattr(settings, "mono_token", "")
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_password", "very-secret")
    checks = {c.name: c for c in dashboard.setup_checks()}
    assert checks["Онлайн-оплата"].ok is False and "MONO_TOKEN" in checks["Онлайн-оплата"].hint
    assert checks["Листи покупцям"].ok is True
    assert "very-secret" not in str(checks)


async def test_dashboard_page(admin_client, make_product, add_order):
    await add_order(status="paid", total="1234")
    await login(admin_client)
    page = (await admin_client.get("/admin/")).text
    assert "Сьогодні" in page and "Зібрати замовлення" in page
    assert "/admin/orders?stage=pack" in page
    # Нулі не показуємо: у списку лише те, що справді треба зробити.
    assert "Вписати ТТН" not in page


async def test_todo_links_open_matching_lists(admin_client, session, make_product, add_order):
    await add_order(status="shipped", delivery_method="nova_poshta")
    await make_product("Без фото", slug="nophoto")
    order = await add_order(status="cancelled")
    session.add(Payment(order_id=order.id, reference="r1", amount=D("1"), status="success", error="Помилка"))
    await session.commit()
    await login(admin_client)
    for t in (await dashboard.collect(session, now=NOW)).todo:
        r = await admin_client.get(t.url)
        assert r.status_code == 200, t.url
        if t.count:
            found = f"з {t.count}" if t.key == "refund" else f"Знайдено: {t.count}<"
            assert found in r.text, (t.key, t.url)


async def test_menu_leads_home(admin_client):
    await login(admin_client)
    assert "Головна" in (await admin_client.get("/admin/product/list")).text
    r = await admin_client.get("/admin/home")
    assert r.status_code == 303 and r.headers["location"].endswith("/admin/")


async def test_check_notifications_button(admin_client, monkeypatch):
    """Власник вписав пошту й Telegram: одна кнопка показує, чи все справді працює."""
    from app import mail, telegram

    sent = []

    async def notify(text):
        sent.append(text)
        return False

    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_user", "shop@example.com")
    monkeypatch.setattr(settings, "telegram_bot_token", "t")
    monkeypatch.setattr(settings, "telegram_chat_id", "1")
    monkeypatch.setattr(mail, "deliver", lambda msg: sent.append(msg))
    monkeypatch.setattr(telegram, "notify", notify)
    await login(admin_client)
    page = (await admin_client.post("/admin/home")).text
    assert len(sent) == 2 and sent[0]["To"] == "shop@example.com"
    assert "Лист: надіслано на shop@example.com" in page
    assert "Telegram: не вдалося" in page


async def test_check_notifications_needs_login(admin_client):
    r = await admin_client.post("/admin/home")
    assert r.status_code in (302, 303) and r.headers["location"].endswith("/login")
