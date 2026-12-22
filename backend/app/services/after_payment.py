"""Кого сповістити після зміни оплати: менеджера в Telegram і покупця листом.

Однаково для вебхука банку й для власної звірки (housekeeping, сторінка замовлення)."""

from app import mail, notifications, telegram
from app.services.payments import CallbackResult


async def announce(result: CallbackResult) -> None:
    if result.newly_paid:
        await telegram.notify(notifications.order_paid(result.order, result.shortages))
        await mail.order_paid(result.order)
    elif result.problem:
        await telegram.notify(notifications.payment_problem(result.order, result.payment))
