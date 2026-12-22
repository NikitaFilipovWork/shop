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
from app.services.alerts import BackInStock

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
    try:
        msg = EmailMessage()
        msg["From"] = settings.smtp_from or settings.smtp_user
        msg["To"] = to
        msg["Subject"] = " ".join(subject.split())  # у назві товару міг бути перенос рядка
        msg.set_content(text)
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
        f"{_to_pay(order)}"
        f"Відділення: {order.np_city_name}, {order.np_warehouse_name}\n"
        f"Статус замовлення: {_order_url(order)}\n" + _signature()
    )


def _pay_link(order: Order) -> str:
    return f"Оплатити або переглянути замовлення: {_order_url(order)}"


def _unpaid_rule() -> str:
    if settings.unpaid_order_days <= 0:
        return ""
    return f"Якщо не оплатити замовлення протягом {settings.unpaid_order_days} дн. після оформлення, воно скасується автоматично.\n\n"


def _to_pay(order: Order) -> str:
    return f"До сплати при отриманні: {money(order.total)}\n\n" if order.is_cod and order.paid_at is None else ""


def created_text(order: Order) -> str:
    if order.is_cod:
        return (
            f"Вітаємо, {order.customer_name}!\n\n"
            f"Замовлення №{order.number} прийнято — {money(order.total)}, оплата при отриманні.\n\n"
            f"{_items(order)}\n\n"
            "Менеджер зателефонує вам, щоб підтвердити замовлення.\n\n"
            f"Статус замовлення: {_order_url(order)}\n" + _signature()
        )
    return (
        f"Вітаємо, {order.customer_name}!\n\n"
        f"Замовлення №{order.number} прийнято — {money(order.total)}.\n\n"
        f"{_items(order)}\n\n"
        f"{_pay_link(order)}\n\n"
        f"{_unpaid_rule()}"
        "Якщо ви вже оплатили, нічого робити не потрібно: лист про оплату надійде окремо.\n" + _signature()
    )


def reminder_text(order: Order) -> str:
    return (
        f"Вітаємо, {order.customer_name}!\n\n"
        f"Ваше замовлення №{order.number} на {money(order.total)} ще не оплачено.\n\n"
        f"{_items(order)}\n\n"
        f"{_pay_link(order)}\n\n"
        f"{_unpaid_rule()}"
        "Якщо замовлення вже не потрібне, просто не зважайте на цей лист.\n" + _signature()
    )


def ready_text(order: Order) -> str:
    return (
        f"Вітаємо, {order.customer_name}!\n\n"
        f"Замовлення №{order.number} зібрано, його можна забрати в магазині. Назвіть номер замовлення.\n\n"
        f"{_items(order)}\n\n"
        f"{_to_pay(order)}"
        f"Адреса й години роботи: {settings.site_url.rstrip('/')}/contacts\n"
        f"Статус замовлення: {_order_url(order)}\n" + _signature()
    )


def cancelled_text(order: Order) -> str:
    if order.paid_at is not None:
        reason = f"Щодо повернення коштів ({money(order.total)}) з вами зв'яжеться менеджер."
    else:
        reason = f"Гроші не списано. Замовити знову: {settings.site_url.rstrip('/')}/catalog"
    return (
        f"Вітаємо, {order.customer_name}!\n\n"
        f"Замовлення №{order.number} скасовано.\n{reason}\n\n"
        f"Замовлення: {_order_url(order)}\n" + _signature()
    )


def back_in_stock_text(item: BackInStock) -> str:
    url = f"{settings.site_url.rstrip('/')}/product/{item.slug}?variant={item.variant_id}"
    return (
        f"Вітаємо!\n\n{item.name} — знову в наявності.\n\nКупити: {url}\n\n"
        "Ви просили повідомити про цей товар. Це одноразовий лист, інших не буде.\n" + _signature()
    )


async def back_in_stock(item: BackInStock) -> bool:
    subject = f"{item.name}: знову в наявності — {settings.shop_name}"
    return await asyncio.to_thread(send, item.email, subject, back_in_stock_text(item))


async def _to_customer(order: Order, what: str, text: str) -> bool:
    subject = f"Замовлення №{order.number} {what} — {settings.shop_name}"
    return await asyncio.to_thread(send, order.customer_email or "", subject, text)


async def order_created(order: Order) -> bool:
    return await _to_customer(order, "прийнято", created_text(order))


async def order_reminder(order: Order) -> bool:
    return await _to_customer(order, "чекає на оплату", reminder_text(order))


async def order_ready(order: Order) -> bool:
    return await _to_customer(order, "можна забрати", ready_text(order))


async def order_cancelled(order: Order) -> bool:
    return await _to_customer(order, "скасовано", cancelled_text(order))


async def order_paid(order: Order) -> bool:
    return await _to_customer(order, "оплачено", paid_text(order))


async def order_shipped(order: Order) -> bool:
    return await _to_customer(order, "відправлено", shipped_text(order))
