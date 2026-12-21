from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Приложение живо (без обращения к БД)."""
    return {"status": "ok"}


@router.get("/health/db")
async def health_db(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, str]:
    """Приложение может выполнить запрос к БД."""
    await session.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
