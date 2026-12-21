from fastapi import APIRouter

from app.api import catalog, health, novaposhta, orders, payments

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(catalog.router)
api_router.include_router(orders.router)
api_router.include_router(novaposhta.router)
api_router.include_router(payments.router)
