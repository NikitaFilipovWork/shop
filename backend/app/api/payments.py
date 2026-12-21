from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.services import payments

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/liqpay/callback")
async def liqpay_callback(
    session: Annotated[AsyncSession, Depends(get_session)],
    data: Annotated[str, Form()],
    signature: Annotated[str, Form()],
) -> dict:
    """Сюди LiqPay надсилає результат оплати (server_url)."""
    try:
        await payments.handle_callback(session, data, signature)
    except payments.BadSignature:
        raise HTTPException(status_code=400, detail="Невірний підпис") from None
    return {"ok": True}
