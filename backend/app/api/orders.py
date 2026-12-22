from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import mail, notifications, ratelimit, telegram
from app.db import get_session
from app.schemas.orders import (
    CheckoutFormOut,
    CheckoutRedirectOut,
    DeliveryOut,
    OrderCreated,
    OrderIn,
    OrderItemOut,
    OrderOut,
)
from app.models import Order, OrderStatus
from app.services import orders, payments
from app.services.after_payment import announce

router = APIRouter(prefix="/orders", tags=["orders"])

Session = Annotated[AsyncSession, Depends(get_session)]


@router.post("", status_code=201)
async def create_order(
    session: Session, data: OrderIn, background: BackgroundTasks, request: Request
) -> OrderCreated:
    if not ratelimit.orders.hit(ratelimit.client_ip(request)):
        raise HTTPException(status_code=429, detail="Забагато замовлень поспіль. Спробуйте за кілька хвилин.")
    try:
        order = await orders.create_order(session, data)
    except orders.CashOnDeliveryOff:
        raise HTTPException(status_code=422, detail="Оплата при отриманні зараз недоступна") from None
    except orders.NotEnoughStock as e:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Частини товарів немає в потрібній кількості",
                "items": [p.model_dump() for p in e.problems],
            },
        ) from None
    background.add_task(telegram.notify, notifications.new_order(order))
    background.add_task(mail.order_created, order)
    return OrderCreated(
        number=order.number, token=order.token, status=order.status, total=order.total
    )


async def _ask_bank(session: AsyncSession, order: Order, background: BackgroundTasks) -> Order:
    """Покупець повернувся з банку, а вебхука ще немає: питаємо банк самі."""
    last = order.payments[-1] if order.payments else None
    if order.status != OrderStatus.new or last is None or last.provider != "mono" or not last.provider_invoice_id:
        return order
    if last.status not in payments.PENDING_STATUSES or not ratelimit.bank_check.hit(last.reference):
        return order
    result = await payments.check_mono(session, last.provider_invoice_id, timeout=5)
    background.add_task(announce, result)
    return await orders.get_order_by_token(session, order.token)


@router.get("/{token}")
async def get_order(session: Session, token: str, background: BackgroundTasks, check: bool = False) -> OrderOut:
    order = await orders.get_order_by_token(session, token)
    if order is None:
        raise HTTPException(status_code=404, detail="Замовлення не знайдено")
    if check:
        order = await _ask_bank(session, order, background)
    return OrderOut(
        number=order.number,
        status=order.status,
        payment_method=order.payment_method,
        payment_status=payments.last_payment_status(order),
        total=order.total,
        items=[
            OrderItemOut(
                variant_id=i.variant_id,
                product_name=i.product_name,
                variant_label=i.variant_label,
                price=i.price,
                qty=i.qty,
            )
            for i in order.items
        ],
        delivery=DeliveryOut(
            method=order.delivery_method,
            city_name=order.np_city_name,
            warehouse_name=order.np_warehouse_name,
        ),
        ttn=order.np_ttn,
    )


@router.post("/{token}/payment")
async def start_payment(
    session: Session, token: str
) -> CheckoutRedirectOut | CheckoutFormOut:
    """Починає оплату: посилання на сторінку monobank або підписана форма LiqPay (поле kind)."""
    order = await orders.get_order_by_token(session, token)
    if order is None:
        raise HTTPException(status_code=404, detail="Замовлення не знайдено")
    try:
        form = await payments.start_payment(session, order)
    except payments.PaymentsDisabled:
        raise HTTPException(
            status_code=503, detail="Онлайн-оплата тимчасово недоступна"
        ) from None
    except payments.ProviderUnavailable:
        raise HTTPException(
            status_code=502, detail="Платіжний сервіс не відповідає, спробуйте ще раз"
        ) from None
    except payments.SoldOut as e:
        raise HTTPException(
            status_code=409,
            detail={"message": "Частини товарів уже немає в наявності", "items": e.items},
        ) from None
    except payments.CashOnDelivery:
        raise HTTPException(status_code=409, detail="Це замовлення оплачується при отриманні") from None
    except payments.AlreadyPaid:
        raise HTTPException(status_code=409, detail="Замовлення вже оплачено") from None
    if isinstance(form, payments.Redirect):
        return CheckoutRedirectOut(url=form.url)
    return CheckoutFormOut(action=form.action, data=form.data, signature=form.signature)
