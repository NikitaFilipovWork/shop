"""Фонові справи сервера кожні 5 хвилин: звірка оплат із банком і скасування неоплаченого.

Порядок важливий: спершу дізнаємося про оплати, і лише потім скасовуємо замовлення.
"""

import asyncio
import logging

from app.services import payments
from app.services.after_payment import announce
from app.services.orders import cancel_stale_orders

log = logging.getLogger(__name__)
INTERVAL = 5 * 60


async def reconcile_payments(session_maker) -> int:
    """Вебхук банку міг загубитися: перевіряємо відкриті рахунки самі."""
    async with session_maker() as session:
        invoices = await payments.pending_invoices(session)
    paid = 0
    for invoice_id in invoices:
        async with session_maker() as session:
            result = await payments.check_mono(session, invoice_id)
        await announce(result)
        paid += result.newly_paid
    return paid


async def _step(name: str, job) -> int:
    try:
        count = await job
        if count:
            log.info("%s: %s", name, count)
        return count
    except Exception:  # noqa: BLE001 — фонова задача не повинна зупиняти сервер
        log.exception("Фонова задача «%s»: помилка", name)
        return 0


async def _cancel(session_maker) -> int:
    async with session_maker() as session:
        return await cancel_stale_orders(session)


async def run_once(session_maker) -> int:
    """Повертає, скільки замовлень скасовано."""
    await _step("Знайдено оплат без вебхука", reconcile_payments(session_maker))
    return await _step("Скасовано неоплачених замовлень", _cancel(session_maker))


async def loop(session_maker) -> None:
    while True:
        await run_once(session_maker)
        await asyncio.sleep(INTERVAL)
