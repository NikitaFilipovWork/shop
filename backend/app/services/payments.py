"""Оплата замовлення через LiqPay.

1. Покупець натискає «Оплатити»: створюємо спробу оплати (Payment) і підписану форму.
2. LiqPay надсилає callback: перевіряємо підпис, суму й статус.
3. Успішна оплата: замовлення стає «Оплачено», залишок списується рівно один раз.
"""

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import liqpay
from app.config import settings
from app.models import Order, OrderStatus, Payment, Variant

log = logging.getLogger(__name__)

PAID_STATUSES = {"success"}


class PaymentsDisabled(Exception):
    """Ключі LiqPay не налаштовані."""


class AlreadyPaid(Exception):
    pass


class BadSignature(Exception):
    pass


@dataclass
class CallbackResult:
    """Що сталося після callback: для сповіщення менеджеру."""

    order: Order | None = None
    payment: Payment | None = None
    newly_paid: bool = False  # замовлення щойно стало оплаченим
    problem: bool = False  # гроші прийшли, але щось не так — треба розібратися


@dataclass
class CheckoutForm:
    action: str
    data: str
    signature: str


def _paid_statuses() -> set[str]:
    return PAID_STATUSES | {"sandbox"} if settings.liqpay_sandbox else PAID_STATUSES


async def start_payment(session: AsyncSession, order: Order) -> CheckoutForm:
    if not (settings.liqpay_public_key and settings.liqpay_private_key):
        raise PaymentsDisabled
    if order.status != OrderStatus.new or order.paid_at is not None:
        raise AlreadyPaid

    payment = Payment(order_id=order.id, liqpay_order_id=liqpay.make_order_id(order.number), amount=order.total)
    session.add(payment)
    await session.commit()

    params = {
        "version": 3,
        "public_key": settings.liqpay_public_key,
        "action": "pay",
        "amount": float(order.total),
        "currency": "UAH",
        "description": f"Оплата замовлення №{order.number}",
        "order_id": payment.liqpay_order_id,
        "language": "uk",
        "result_url": f"{settings.site_url.rstrip('/')}/order/{order.token}?payment=1",
        "server_url": f"{settings.api_url.rstrip('/')}/api/payments/liqpay/callback",
    }
    if settings.liqpay_sandbox:
        params["sandbox"] = "1"
    data = liqpay.encode(params)
    return CheckoutForm(liqpay.CHECKOUT_URL, data, liqpay.sign(data, settings.liqpay_private_key))


async def handle_callback(session: AsyncSession, data: str, signature: str) -> CallbackResult:
    if not settings.liqpay_private_key or not liqpay.verify(data, signature, settings.liqpay_private_key):
        raise BadSignature
    params = liqpay.decode(data)

    payment = await session.scalar(
        select(Payment).where(Payment.liqpay_order_id == str(params.get("order_id", ""))).with_for_update()
    )
    if payment is None:
        log.warning("LiqPay callback для невідомого платежу: %s", params.get("order_id"))
        return CallbackResult()

    status = str(params.get("status", ""))
    # Цей самий платіж уже підтверджено раніше (LiqPay шле callback повторно) — нічого не робимо.
    was_paid = payment.status in _paid_statuses()
    payment.status = status
    payment.raw = json.dumps(params, ensure_ascii=False)
    if params.get("payment_id") is not None:
        payment.liqpay_payment_id = str(params["payment_id"])
    if not was_paid:
        payment.error = str(params.get("err_description") or params.get("err_code") or "")

    order = await session.scalar(
        select(Order).where(Order.id == payment.order_id).options(selectinload(Order.items)).with_for_update()
    )
    result = CallbackResult(order=order, payment=payment)
    if status in _paid_statuses() and not was_paid:
        amount_ok = Decimal(str(params.get("amount", 0))) == order.total and params.get("currency") == "UAH"
        if not amount_ok:
            log.error("LiqPay: сума не збігається, замовлення %s: %s", order.number, params.get("amount"))
            payment.error = "Сума або валюта не збігається із замовленням"
            result.problem = True
        elif order.status == OrderStatus.cancelled:
            log.error("LiqPay: оплачено скасоване замовлення %s", order.number)
            payment.error = "Оплачено скасоване замовлення: потрібно повернути кошти покупцю"
            result.problem = True
        elif order.paid_at is not None:
            log.error("LiqPay: повторна оплата замовлення %s (%s)", order.number, payment.liqpay_order_id)
            payment.error = "Повторна оплата вже оплаченого замовлення: потрібно повернути кошти покупцю"
            result.problem = True
        else:
            await _mark_paid(session, order)
            result.newly_paid = True

    await session.commit()
    return result


async def _mark_paid(session: AsyncSession, order: Order) -> None:
    order.status = OrderStatus.paid
    order.paid_at = datetime.now(UTC)
    qty = {i.variant_id: i.qty for i in order.items if i.variant_id is not None}
    # Блокуємо рядки завжди в порядку id, щоб дві одночасні оплати не заблокували одна одну.
    variants = await session.scalars(
        select(Variant).where(Variant.id.in_(qty)).order_by(Variant.id).with_for_update()
    )
    for variant in variants:
        # Товар могли продати в магазині, поки покупець платив: у мінус не йдемо,
        # менеджер побачить оплачене замовлення і вирішить, що робити.
        variant.stock = max(0, variant.stock - qty[variant.id])


def last_payment_status(order: Order) -> str | None:
    return order.payments[-1].status if order.payments else None
