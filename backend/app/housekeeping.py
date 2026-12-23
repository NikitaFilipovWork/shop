"""Фонові справи сервера кожні 5 хвилин: звірка оплат із банком, скасування неоплаченого, нагадування, фото.

Порядок важливий: спершу дізнаємося про оплати, і лише потім скасовуємо замовлення.
"""

import asyncio
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from app import backups, mail, photos
from app.config import settings
from app.services import alerts, payments
from app.services.after_payment import announce
from app.services.orders import cancel_stale_orders, orders_to_remind

log = logging.getLogger(__name__)
INTERVAL = 5 * 60
KYIV = ZoneInfo("Europe/Kyiv")
# Уночі листів не надсилаємо.
MAIL_HOURS = range(9, 21)


def kyiv_now() -> datetime:
    return datetime.now(KYIV)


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
        cancelled = await cancel_stale_orders(session)
    for order in cancelled:
        await mail.order_cancelled(order)
    return len(cancelled)


async def _remind(session_maker) -> int:
    if not settings.smtp_host or kyiv_now().hour not in MAIL_HOURS:
        return 0
    async with session_maker() as session:
        forgotten = await orders_to_remind(session)
    for order in forgotten:
        await mail.order_reminder(order)
    return len(forgotten)


async def _back_in_stock(session_maker) -> int:
    if not settings.smtp_host or kyiv_now().hour not in MAIL_HOURS:
        return 0
    async with session_maker() as session:
        ready = await alerts.take_ready(session)
    for item in ready:
        await mail.back_in_stock(item)
    return len(ready)


async def _photos(session_maker) -> int:
    """Пошук фото міг обірватися (перезапуск, Vivat не відповідав) — продовжуємо з товарів, яких ще не шукали."""
    if not settings.vivat_photos or photos.photo_job.running:
        return 0
    async with session_maker() as session:
        if not await photos.has_new(session):
            return 0
    return int(photos.photo_job.start(session_maker))


async def run_once(session_maker) -> int:
    """Повертає, скільки замовлень скасовано."""
    await _step("Знайдено оплат без вебхука", reconcile_payments(session_maker))
    cancelled = await _step("Скасовано неоплачених замовлень", _cancel(session_maker))
    await _step("Нагадувань про оплату", _remind(session_maker))
    await _step("Листів «знову в наявності»", _back_in_stock(session_maker))
    await _step("Копій бази надіслано в Telegram", backups.watch.run())
    await _step("Запущено пошук фото", _photos(session_maker))
    return cancelled


async def loop(session_maker) -> None:
    while True:
        await run_once(session_maker)
        await asyncio.sleep(INTERVAL)
