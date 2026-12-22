from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    Header,
    HTTPException,
    Request,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app import mail, notifications, telegram
from app.db import get_session
from app.services import payments

router = APIRouter(prefix="/payments", tags=["payments"])

Session = Annotated[AsyncSession, Depends(get_session)]


def _notify(background: BackgroundTasks, result: payments.CallbackResult) -> None:
    # Сповіщення — після відповіді платіжному сервісу, щоб повільний Telegram її не затримував.
    if result.newly_paid:
        background.add_task(telegram.notify, notifications.order_paid(result.order, result.shortages))
        background.add_task(mail.order_paid, result.order)
    elif result.problem:
        background.add_task(
            telegram.notify, notifications.payment_problem(result.order, result.payment)
        )


@router.post("/liqpay/callback")
async def liqpay_callback(
    session: Session,
    data: Annotated[str, Form()],
    signature: Annotated[str, Form()],
    background: BackgroundTasks,
) -> dict:
    """Сюди LiqPay надсилає результат оплати (server_url)."""
    try:
        result = await payments.handle_callback(session, data, signature)
    except payments.BadSignature:
        raise HTTPException(status_code=400, detail="Невірний підпис") from None
    _notify(background, result)
    return {"ok": True}


@router.post("/mono/webhook")
async def mono_webhook(
    session: Session,
    request: Request,
    background: BackgroundTasks,
    x_sign: Annotated[str | None, Header()] = None,
) -> dict:
    """Сюди monobank надсилає зміни статусу рахунку (webHookUrl)."""
    body = await request.body()
    try:
        result = await payments.handle_mono_webhook(session, body, x_sign)
    except payments.BadSignature:
        raise HTTPException(status_code=400, detail="Невірний підпис") from None
    except ValueError:
        raise HTTPException(status_code=400, detail="Невірне тіло запиту") from None
    _notify(background, result)
    return {"ok": True}
