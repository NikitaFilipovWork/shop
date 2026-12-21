from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import notifications, ratelimit, telegram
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
from app.services import orders, payments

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
    except orders.NotEnoughStock as e:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Частини товарів немає в потрібній кількості",
                "items": [p.model_dump() for p in e.problems],
            },
        ) from None
    background.add_task(telegram.notify, notifications.new_order(order))
    return OrderCreated(
        number=order.number, token=order.token, status=order.status, total=order.total
    )


@router.get("/{token}")
async def get_order(session: Session, token: str) -> OrderOut:
    order = await orders.get_order_by_token(session, token)
    if order is None:
        raise HTTPException(status_code=404, detail="Замовлення не знайдено")
    return OrderOut(
        number=order.number,
        status=order.status,
        payment_status=payments.last_payment_status(order),
        total=order.total,
        items=[
            OrderItemOut(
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
    except payments.AlreadyPaid:
        raise HTTPException(status_code=409, detail="Замовлення вже оплачено") from None
    if isinstance(form, payments.Redirect):
        return CheckoutRedirectOut(url=form.url)
    return CheckoutFormOut(action=form.action, data=form.data, signature=form.signature)
