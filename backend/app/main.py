import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import media, seo
from app.api import api_router
from app.config import production_problems, settings

if problems := production_problems(settings):
    # Краще не запуститися, ніж працювати в інтернеті зі слабким паролем чи тестовою оплатою.
    raise RuntimeError("Налаштування не готові для справжнього сайту:\n- " + "\n- ".join(problems))

@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app import housekeeping
    from app.db import SessionLocal

    task = asyncio.create_task(housekeeping.loop(SessionLocal))
    yield
    task.cancel()


app = FastAPI(
    lifespan=lifespan,
    title="Магазин канцелярії — API",
    version="0.1.0",
    # Опис API (/docs) потрібен лише під час розробки.
    docs_url=None if settings.environment == "production" else "/docs",
    redoc_url=None,
    openapi_url=None if settings.environment == "production" else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(media.router)
app.include_router(seo.api)
app.include_router(seo.root)

from app.admin import setup_admin

admin = setup_admin(app)
