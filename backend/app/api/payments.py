from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import notifications, telegram
from app.db import get_session
from app.services import payments

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/liqpay/callback")
async def liqpay_callback(
    session: Annotated[AsyncSession, Depends(get_session)],
    data: Annotated[str, Form()],
    signature: Annotated[str, Form()],
    background: BackgroundTasks,
) -> dict:
    """Сюди LiqPay надсилає результат оплати (server_url)."""
    try:
        result = await payments.handle_callback(session, data, signature)
    except payments.BadSignature:
        raise HTTPException(status_code=400, detail="Невірний підпис") from None
    # Сповіщення — після відповіді LiqPay, щоб повільний Telegram її не затримував.
    if result.newly_paid:
        background.add_task(telegram.notify, notifications.order_paid(result.order))
    elif result.problem:
        background.add_task(telegram.notify, notifications.payment_problem(result.order, result.payment))
    return {"ok": True}
