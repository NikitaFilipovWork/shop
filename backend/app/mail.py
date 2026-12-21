"""Листи покупцю (SMTP). Вимкнено, поки SMTP_HOST порожній.

Підійде будь-яка пошта з SMTP: Gmail (пароль застосунку), ukr.net, пошта хостингу.
Збій пошти ніколи не ламає замовлення чи оплату — лише запис у журнал.
"""

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import settings
from app.models import Order
from app.notifications import money

log = logging.getLogger(__name__)


def deliver(msg: EmailMessage) -> None:
    """Відправка через SMTP (у тестах підміняється)."""
    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=15) as s:
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            s.starttls(context=context)
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)


def send(to: str, subject: str, text: str) -> bool:
    if not (settings.smtp_host and to):
        return False
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    try:
        deliver(msg)
        return True
    except Exception:  # noqa: BLE001 — будь-який збій пошти лише в журнал
        log.exception("Не вдалося надіслати лист на %s", to)
        return False


def _order_url(order: Order) -> str:
    return f"{settings.site_url.rstrip('/')}/order/{order.token}"


def _signature() -> str:
    return f"\n—\n{settings.shop_name}\n{settings.site_url}\n"


def _items(order: Order) -> str:
    lines = []
    for i in order.items:
        label = f" ({i.variant_label})" if i.variant_label else ""
        lines.append(f"• {i.product_name}{label} × {i.qty} — {money(i.price * i.qty)}")
    return "\n".join(lines)


def paid_text(order: Order) -> str:
    if order.delivery_method == "pickup":
        next_step = "Ми зберемо замовлення й повідомимо, коли його можна буде забрати."
    else:
        next_step = (
            f"Ми відправимо його Новою Поштою ({order.np_city_name}, {order.np_warehouse_name}) "
            "і надішлемо номер накладної."
        )
    return (
        f"Вітаємо, {order.customer_name}!\n\n"
        f"Замовлення №{order.number}: оплату отримано — {money(order.total)}. Дякуємо!\n\n"
        f"{_items(order)}\n\n{next_step}\n\n"
        f"Статус замовлення: {_order_url(order)}\n" + _signature()
    )


def shipped_text(order: Order) -> str:
    track = f"https://novaposhta.ua/tracking/?cargo_number={order.np_ttn}"
    return (
        f"Вітаємо, {order.customer_name}!\n\n"
        f"Замовлення №{order.number} відправлено Новою Поштою.\n"
        f"Номер накладної (ТТН): {order.np_ttn}\n"
        f"Відстежити посилку: {track}\n\n"
        f"Відділення: {order.np_city_name}, {order.np_warehouse_name}\n"
        f"Статус замовлення: {_order_url(order)}\n" + _signature()
    )


async def order_paid(order: Order) -> bool:
    return await asyncio.to_thread(
        send, order.customer_email or "", f"Замовлення №{order.number} оплачено — {settings.shop_name}", paid_text(order)
    )


async def order_shipped(order: Order) -> bool:
    return await asyncio.to_thread(
        send, order.customer_email or "", f"Замовлення №{order.number} відправлено — {settings.shop_name}", shipped_text(order)
    )
