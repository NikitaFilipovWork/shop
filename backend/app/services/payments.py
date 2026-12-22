"""Оплата замовлення: monobank (основний сервіс) або LiqPay (запасний), див. settings.payment_provider.

1. Покупець натискає «Оплатити»: створюємо спробу оплати (Payment) і рахунок у monobank
   (або підписану форму LiqPay).
2. Сервіс надсилає результат (вебхук / callback): перевіряємо підпис, суму й статус.
3. Успішна оплата: замовлення стає «Оплачено», залишок списується рівно один раз.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import liqpay, monopay
from app.config import settings
from app.models import Order, OrderStatus, Payment, Product, Variant
from app.services import stock

log = logging.getLogger(__name__)

PAID_STATUSES = {"success"}
REFUND_STATUSES = {"reversed"}
PENDING_STATUSES = {"created", "processing"}

INVOICE_LIFETIME = timedelta(hours=1)
INVOICE_REUSE = timedelta(minutes=50)  # трохи менше, ніж живе рахунок, — щоб покупець устиг заплатити
# Скільки часу після створення рахунку стежимо за ним самі (якщо вебхук загубився).
WATCH = timedelta(hours=26)


class PaymentsDisabled(Exception):
    """Ключі платіжного сервісу не налаштовані."""


class ProviderUnavailable(Exception):
    """Платіжний сервіс не відповів."""


class AlreadyPaid(Exception):
    pass


class CashOnDelivery(Exception):
    """Замовлення з оплатою при отриманні: онлайн не платять."""


@dataclass
class SoldOut(Exception):
    """Поки покупець збирався платити, товар розкупили: гроші за нього не беремо."""

    items: list[dict]  # label, requested, available


class BadSignature(Exception):
    pass


@dataclass
class CallbackResult:
    """Що сталося після callback: для сповіщення менеджеру."""

    order: Order | None = None
    payment: Payment | None = None
    newly_paid: bool = False  # замовлення щойно стало оплаченим
    problem: bool = False  # гроші прийшли, але щось не так — треба розібратися
    shortages: list[stock.Shortage] = field(default_factory=list)  # оплачено, але на складі вже немає


@dataclass
class CheckoutForm:
    """LiqPay: форму треба відправити POST-ом на action."""

    action: str
    data: str
    signature: str
    kind: str = "form"


@dataclass
class Redirect:
    """monobank: покупця треба перенаправити на сторінку оплати."""

    url: str
    kind: str = "redirect"


def _paid_statuses() -> set[str]:
    return PAID_STATUSES | {"sandbox"} if settings.liqpay_sandbox else PAID_STATUSES


def _return_url(order: Order) -> str:
    return f"{settings.site_url.rstrip('/')}/order/{order.token}?payment=1"


def _webhook_url(path: str) -> str:
    return f"{settings.api_url.rstrip('/')}/api/payments/{path}"


async def start_payment(session: AsyncSession, order: Order) -> CheckoutForm | Redirect:
    _check_can_pay(order)
    await _check_stock(session, order)
    if settings.payment_provider == "liqpay":
        return await _start_liqpay(session, order)
    return await _start_mono(session, order)


def _check_can_pay(order: Order) -> None:
    if order.is_cod:
        raise CashOnDelivery
    if order.status != OrderStatus.new or order.paid_at is not None:
        raise AlreadyPaid


async def _check_stock(session: AsyncSession, order: Order) -> None:
    ids = [i.variant_id for i in order.items if i.variant_id is not None]
    rows = await session.execute(
        select(Variant.id, Variant.stock).join(Product).where(Variant.id.in_(ids), Product.is_published.is_(True))
    )
    stocks = {vid: left for vid, left in rows}
    missing = [
        {
            "label": f"{i.product_name} ({i.variant_label})" if i.variant_label else i.product_name,
            "requested": i.qty,
            "available": stocks.get(i.variant_id, 0),
        }
        for i in order.items
        if stocks.get(i.variant_id, 0) < i.qty
    ]
    if missing:
        raise SoldOut(missing)


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=UTC)  # SQLite у тестах віддає час без зони


def _open_invoice(order: Order) -> Payment | None:
    """Рахунок, який покупець уже відкривав і ще може оплатити."""
    fresh = datetime.now(UTC) - INVOICE_REUSE
    for p in reversed(order.payments):
        if p.provider == "mono" and p.status in PENDING_STATUSES and p.page_url and p.amount == order.total:
            return p if _aware(p.created_at) > fresh else None
    return None


async def _start_mono(session: AsyncSession, order: Order) -> Redirect:
    if not settings.mono_token:
        raise PaymentsDisabled

    if existing := _open_invoice(order):
        return Redirect(existing.page_url)

    reference = liqpay.make_order_id(order.number)
    body = {
        "amount": monopay.kopecks(order.total),
        "ccy": 980,
        "merchantPaymInfo": {
            "reference": reference,
            "destination": f"Оплата замовлення №{order.number}",
            "comment": f"Оплата замовлення №{order.number}",
            # Кошик потрібен для фіскального чека, якщо в кабінеті monobank підключено ПРРО.
            "basketOrder": basket(order),
        },
        "redirectUrl": _return_url(order),
        "webHookUrl": _webhook_url("mono/webhook"),
        "paymentType": "debit",
        # Рахунок живе недовго: менше шансів, що товар тим часом продадуть. Новий створюється кліком.
        "validity": int(INVOICE_LIFETIME.total_seconds()),
    }
    if order.customer_email:
        body["merchantPaymInfo"]["customerEmails"] = [order.customer_email]
    try:
        invoice_id, page_url = await monopay.create_invoice(body)
    except monopay.MonoError:
        raise ProviderUnavailable from None

    session.add(
        Payment(
            order_id=order.id,
            provider="mono",
            reference=reference,
            provider_invoice_id=invoice_id,
            page_url=page_url,
            amount=order.total,
        )
    )
    await session.commit()
    return Redirect(page_url)


def basket(order: Order) -> list[dict]:
    """Склад замовлення для чека monobank: ціни в копійках."""
    items = []
    for item in order.items:
        price = monopay.kopecks(item.price)
        name = (
            f"{item.product_name} ({item.variant_label})"
            if item.variant_label
            else item.product_name
        )
        items.append(
            {
                "name": name,
                "qty": item.qty,
                "sum": price,
                "total": price * item.qty,
                "unit": "шт.",
                "code": item.sku or f"V{item.variant_id or item.id}",
            }
        )
    return items


async def _start_liqpay(session: AsyncSession, order: Order) -> CheckoutForm:
    if not (settings.liqpay_public_key and settings.liqpay_private_key):
        raise PaymentsDisabled

    payment = Payment(
        order_id=order.id,
        provider="liqpay",
        reference=liqpay.make_order_id(order.number),
        amount=order.total,
    )
    session.add(payment)
    await session.commit()

    params = {
        "version": 3,
        "public_key": settings.liqpay_public_key,
        "action": "pay",
        "amount": float(order.total),
        "currency": "UAH",
        "description": f"Оплата замовлення №{order.number}",
        "order_id": payment.reference,
        "language": "uk",
        "result_url": _return_url(order),
        "server_url": _webhook_url("liqpay/callback"),
    }
    if settings.liqpay_sandbox:
        params["sandbox"] = "1"
    data = liqpay.encode(params)
    return CheckoutForm(
        liqpay.CHECKOUT_URL, data, liqpay.sign(data, settings.liqpay_private_key)
    )


async def handle_callback(
    session: AsyncSession, data: str, signature: str
) -> CallbackResult:
    """Callback від LiqPay."""
    if not settings.liqpay_private_key or not liqpay.verify(
        data, signature, settings.liqpay_private_key
    ):
        raise BadSignature
    params = liqpay.decode(data)

    payment = await session.scalar(
        select(Payment)
        .where(Payment.reference == str(params.get("order_id", "")))
        .with_for_update()
    )
    if payment is None:
        log.warning(
            "LiqPay callback для невідомого платежу: %s", params.get("order_id")
        )
        return CallbackResult()

    status = str(params.get("status", ""))
    return await _apply(
        session,
        payment,
        status=status,
        paid=status in _paid_statuses(),
        amount_ok=lambda order: (
            Decimal(str(params.get("amount", 0))) == order.total
            and params.get("currency") == "UAH"
        ),
        raw=params,
        provider_payment_id=params.get("payment_id"),
        error=str(params.get("err_description") or params.get("err_code") or ""),
    )


async def handle_mono_webhook(
    session: AsyncSession, body: bytes, x_sign: str | None
) -> CallbackResult:
    """Вебхук від monobank: тіло підписане ECDSA, підпис у заголовку X-Sign."""
    if not settings.mono_token or not await monopay.verify(body, x_sign):
        raise BadSignature
    params = json.loads(body)
    if not isinstance(params, dict):
        raise ValueError("Очікувався JSON-об'єкт")  # noqa: TRY004 — API відповідає 400
    return await _apply_mono(session, params)


async def check_mono(session: AsyncSession, invoice_id: str, timeout: float = monopay.TIMEOUT) -> CallbackResult:
    """Самі питаємо monobank про рахунок. Далі — та сама обробка, що й для вебхука."""
    if not settings.mono_token:
        return CallbackResult()
    try:
        params = await monopay.invoice_status(invoice_id, timeout)
    except monopay.MonoError as e:
        log.warning("monobank: не вдалося перевірити рахунок %s: %s", invoice_id, e)
        return CallbackResult()
    return await _apply_mono(session, params)


async def pending_invoices(session: AsyncSession) -> list[str]:
    """Недавні рахунки monobank, про які ще немає остаточної відповіді."""
    rows = await session.scalars(
        select(Payment.provider_invoice_id)
        .where(
            Payment.provider == "mono",
            Payment.status.in_(PENDING_STATUSES),
            Payment.provider_invoice_id.is_not(None),
            Payment.created_at > datetime.now(UTC) - WATCH,
        )
        .order_by(Payment.id)
        .limit(200)
    )
    return list(rows)


async def _apply_mono(session: AsyncSession, params: dict) -> CallbackResult:
    payment = await session.scalar(
        select(Payment)
        .where(Payment.provider_invoice_id == str(params.get("invoiceId", "")))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if payment is None:
        log.warning(
            "monobank: вебхук для невідомого рахунку: %s", params.get("invoiceId")
        )
        return CallbackResult()

    # monobank не гарантує порядок вебхуків: старіша подія не має перезаписати новішу.
    modified = _parse_time(params.get("modifiedDate"))
    known = payment.provider_modified_at
    if known is not None and known.tzinfo is None:
        known = known.replace(tzinfo=UTC)
    if modified is not None and known is not None and modified < known:
        log.info(
            "monobank: застарілий вебхук %s (%s), пропускаємо",
            payment.reference,
            params.get("status"),
        )
        await session.rollback()
        return CallbackResult()
    if modified is not None:
        payment.provider_modified_at = modified

    status = str(params.get("status", ""))
    payment_info = params.get("paymentInfo") or {}
    return await _apply(
        session,
        payment,
        status=status,
        paid=status == "success",
        amount_ok=lambda order: (
            params.get("amount") == monopay.kopecks(order.total)
            and params.get("ccy", 980) == 980
        ),
        raw=params,
        provider_payment_id=payment_info.get("tranId") or payment_info.get("rrn"),
        error=str(params.get("failureReason") or params.get("errCode") or ""),
    )


def _parse_time(value) -> datetime | None:
    if not value:
        return None
    try:
        t = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


async def _apply(
    session: AsyncSession,
    payment: Payment,
    *,
    status: str,
    paid: bool,
    amount_ok: Callable[[Order], bool],
    raw: dict,
    provider_payment_id,
    error: str,
) -> CallbackResult:
    """Спільна логіка для всіх платіжних сервісів: статус, перевірки, зарахування оплати."""
    # Цей самий платіж уже підтверджено раніше (сервіс шле повідомлення повторно) — гроші не зараховуємо вдруге.
    was_paid = payment.status in _paid_statuses()
    payment.status = status
    payment.raw = json.dumps(raw, ensure_ascii=False)
    if provider_payment_id is not None:
        payment.provider_payment_id = str(provider_payment_id)
    if not was_paid:
        payment.error = error

    order = await session.scalar(
        select(Order)
        .where(Order.id == payment.order_id)
        .options(selectinload(Order.items))
        .with_for_update()
        # Перечитуємо з бази: поки ми чекали на замок чи відповідь банку, оплату міг зарахувати інший запит.
        .execution_options(populate_existing=True)
    )
    result = CallbackResult(order=order, payment=payment)
    if paid and not was_paid:
        if not amount_ok(order):
            log.error(
                "Оплата: сума не збігається, замовлення %s (%s)",
                order.number,
                payment.reference,
            )
            payment.error = "Сума або валюта не збігається із замовленням"
            result.problem = True
        elif order.status == OrderStatus.cancelled:
            log.error("Оплата: оплачено скасоване замовлення %s", order.number)
            payment.error = (
                "Оплачено скасоване замовлення: потрібно повернути кошти покупцю"
            )
            result.problem = True
        elif order.paid_at is not None:
            log.error(
                "Оплата: повторна оплата замовлення %s (%s)",
                order.number,
                payment.reference,
            )
            payment.error = "Повторна оплата вже оплаченого замовлення: потрібно повернути кошти покупцю"
            result.problem = True
        else:
            result.shortages = await _mark_paid(session, order)
            result.newly_paid = True
    elif was_paid and status in REFUND_STATUSES:
        payment.error = "Кошти повернуто покупцю. Якщо товар не відправляєте — скасуйте замовлення: він повернеться в залишок"
        result.problem = True

    await session.commit()
    return result


async def _mark_paid(session: AsyncSession, order: Order) -> list[stock.Shortage]:
    order.status = OrderStatus.paid
    order.paid_at = datetime.now(UTC)
    # Товар могли продати в магазині, поки покупець платив: у мінус не йдемо, менеджер дізнається про нестачу.
    shortages = await stock.take(session, order.items)
    if shortages:
        order.manager_note = stock.add_note(order.manager_note, stock.shortage_note(shortages))
    return shortages


def last_payment_status(order: Order) -> str | None:
    return order.payments[-1].status if order.payments else None
