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

from app.config import settings
from app.db import get_session
from app.schemas.orders import PaymentMethodsOut
from app.services import payments
from app.services.after_payment import announce

router = APIRouter(prefix="/payments", tags=["payments"])

Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("/methods")
async def methods() -> PaymentMethodsOut:
    return PaymentMethodsOut(online=settings.online_payment, cod=settings.cash_on_delivery)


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
    # Після відповіді платіжному сервісу, щоб повільний Telegram її не затримував.
    background.add_task(announce, result)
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
    # Після відповіді платіжному сервісу, щоб повільний Telegram її не затримував.
    background.add_task(announce, result)
    return {"ok": True}
