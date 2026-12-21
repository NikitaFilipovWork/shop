from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import media
from app.api import api_router
from app.config import settings

app = FastAPI(title="Магазин канцелярії — API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(media.router)

from app.admin import setup_admin  # noqa: E402  (после создания app)

admin = setup_admin(app)
