"""Фонові справи сервера раз на годину: скасування неоплачених замовлень."""

import asyncio
import logging

from app.services.orders import cancel_stale_orders

log = logging.getLogger(__name__)
INTERVAL = 60 * 60


async def run_once(session_maker) -> int:
    try:
        async with session_maker() as session:
            cancelled = await cancel_stale_orders(session)
        if cancelled:
            log.info("Скасовано неоплачених замовлень: %s", cancelled)
        return cancelled
    except Exception:  # noqa: BLE001 — фонова задача не повинна зупиняти сервер
        log.exception("Фонова задача: помилка")
        return 0


async def loop(session_maker) -> None:
    while True:
        await run_once(session_maker)
        await asyncio.sleep(INTERVAL)
