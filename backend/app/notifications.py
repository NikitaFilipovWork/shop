"""Тексти сповіщень для менеджера (Telegram, HTML)."""

from decimal import Decimal
from html import escape

from app.config import settings
from app.models import Order, Payment


def money(value: Decimal) -> str:
    """Decimal('2399.00') → «2 399 грн», Decimal('99.50') → «99,50 грн»."""
    whole = value == value.to_integral_value()
    text = f"{value:,.0f}" if whole else f"{value:,.2f}"
    return text.replace(",", " ").replace(".", ",") + " грн"


def _admin_link(order: Order) -> str:
    return f"{settings.api_url.rstrip('/')}/admin/order/details/{order.id}"


def _delivery(order: Order) -> str:
    if order.delivery_method == "pickup":
        return "Самовивіз"
    return f"Нова Пошта: {order.np_city_name}, {order.np_warehouse_name}"


def new_order(order: Order) -> str:
    lines = [
        f"🛒 <b>Нове замовлення №{order.number}</b> — {money(order.total)}, очікує оплати",
        "",
        f"{escape(order.customer_name)}, {escape(order.customer_phone)}",
        escape(_delivery(order)),
        "",
    ]
    for item in order.items:
        label = f" ({item.variant_label})" if item.variant_label else ""
        lines.append(f"• {escape(item.product_name + label)} × {item.qty} — {money(item.price * item.qty)}")
    if order.comment:
        lines += ["", f"Коментар: {escape(order.comment)}"]
    lines += ["", _admin_link(order)]
    return "\n".join(lines)


def order_paid(order: Order, shortages: list | None = None) -> str:
    # Тестовий режим буває лише в LiqPay; для monobank тестовий чи бойовий — визначає сам токен.
    mode = " (тестовий режим)" if settings.payment_provider == "liqpay" and settings.liqpay_sandbox else ""
    return "\n".join(
        [
            f"✅ <b>Оплачено замовлення №{order.number}</b> — {money(order.total)}{mode}",
            f"{escape(order.customer_name)}, {escape(order.customer_phone)}",
            escape(_delivery(order)),
            *(["", "⚠️ <b>Не вистачає на складі</b> (продали, поки покупець платив):"] if shortages else []),
            *(f"• {escape(str(s))}" for s in shortages or []),
            "",
            _admin_link(order),
        ]
    )


def payment_problem(order: Order, payment: Payment) -> str:
    return "\n".join(
        [
            f"⚠️ <b>Проблема з оплатою замовлення №{order.number}</b>",
            escape(payment.error),
            f"Оплата {escape(payment.reference)}, {money(payment.amount)}",
            "",
            _admin_link(order),
        ]
    )
