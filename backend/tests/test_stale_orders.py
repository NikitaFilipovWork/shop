"""Неоплачені замовлення скасовуються самі через кілька днів (як у великих магазинах),
щоб в адмінці не накопичувалися «Нове, очікує оплати» від тих, хто передумав."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.config import settings
from app.models import Order
from app.services.orders import cancel_stale_orders


def make(number, status, age_days, paid=False):
    now = datetime.now(UTC)
    return Order(
        number=number, token=number, status=status, customer_name="О", customer_phone="+380671234567",
        delivery_method="pickup", total=Decimal("1"), created_at=now - timedelta(days=age_days),
        paid_at=now if paid else None,
    )


async def test_cancels_only_old_unpaid(session, monkeypatch):
    monkeypatch.setattr(settings, "unpaid_order_days", 3)
    session.add_all([
        make("1", "new", 4),  # старе неоплачене — скасувати
        make("2", "new", 1),  # свіже — чекаємо оплату
        make("3", "paid", 10, paid=True),
        make("4", "processing", 10, paid=True),
    ])
    await session.commit()

    assert len(await cancel_stale_orders(session)) == 1

    session.expire_all()
    statuses = {o.number: (o.status, o.manager_note) for o in await session.scalars(select(Order))}
    assert statuses["1"][0] == "cancelled"
    assert "не оплачено" in statuses["1"][1]
    assert [statuses[n][0] for n in "234"] == ["new", "paid", "processing"]


async def test_zero_days_disables(session, monkeypatch):
    monkeypatch.setattr(settings, "unpaid_order_days", 0)
    session.add(make("1", "new", 30))
    await session.commit()
    assert await cancel_stale_orders(session) == []


async def test_housekeeping_runs_with_its_own_session(session, monkeypatch):
    """Фоновий обхід раз на годину: власна сесія бази, помилки не зупиняють сервер."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app import housekeeping

    monkeypatch.setattr(settings, "unpaid_order_days", 3)
    session.add(make("1", "new", 5))
    await session.commit()

    assert await housekeeping.run_once(async_sessionmaker(session.bind, expire_on_commit=False)) == 1

    def broken():
        raise RuntimeError("db down")

    assert await housekeeping.run_once(broken) == 0  # не падає
